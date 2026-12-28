package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.databind.ObjectMapper
import java.nio.channels.FileChannel
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.StandardCopyOption.*
import java.nio.file.StandardOpenOption.*
import software.amazon.awssdk.services.dynamodb.DynamoDbClient
import software.amazon.awssdk.services.dynamodb.model.*

interface ResearchRepository {
    fun ballot(key: String): Ballot
    fun ballots(): Sequence<Pair<String, Ballot>>
    fun saveBallot(key: String, next: Ballot, control: ResearchControl): Boolean
    fun researchDay(day: String): ResearchDay?
    fun control(): ResearchControl
    fun run(id: String): ResearchRun?
    /** Commit the new control version and optional run together, or return false on contention. */
    fun commit(next: ResearchControl, run: ResearchRun?, day: ResearchDay? = null): Boolean
}

class LocalResearchRepository(private val dir: Path, private val mapper: ObjectMapper) : ResearchRepository {
    data class Snapshot(val control: ResearchControl, val runs: Map<String, ResearchRun>,
                        val ballots: Map<String, Ballot> = emptyMap(),
                        val days: Map<String, ResearchDay> = emptyMap())
    private val file = dir.resolve("jobs.json")
    private companion object { val monitor = Any() }

    init { Files.createDirectories(dir) }

    private fun read() = if (Files.exists(file)) mapper.readValue(file.toFile(), Snapshot::class.java)
        else Snapshot(ResearchControl(), emptyMap())

    override fun researchDay(day: String) = read().days[day]
    override fun control() = read().control
    override fun run(id: String) = read().runs[id]

    override fun ballot(key: String) = read().ballots[key] ?: Ballot()

    override fun ballots() = read().ballots.asSequence().map { it.key to it.value }

    override fun saveBallot(key: String, next: Ballot, control: ResearchControl) = write { old ->
        if (control.version != old.control.version + 1) return@write null
        if (next.version != (old.ballots[key]?.version ?: 0L) + 1) null
        else old.copy(control = control, ballots = old.ballots + (key to next))
    }

    override fun commit(next: ResearchControl, run: ResearchRun?, day: ResearchDay?) = write { old ->
        if (next.version != old.control.version + 1) null
        else old.copy(control = next, days = if (day == null) old.days else old.days + (day.day to day),
            runs = if (run == null) old.runs else old.runs + (run.id to run))
    }

    private fun write(change: (Snapshot) -> Snapshot?): Boolean = synchronized(monitor) {
        FileChannel.open(dir.resolve("jobs.lock"), CREATE, WRITE).use { channel ->
            channel.lock().use {
                val snapshot = change(read()) ?: return false
                val tmp = dir.resolve("jobs.tmp")
                mapper.writeValue(tmp.toFile(), snapshot)
                Files.move(tmp, file, ATOMIC_MOVE, REPLACE_EXISTING)
                true
            }
        }
    }
}

class DynamoResearchRepository(
    private val table: String, private val client: DynamoDbClient, private val mapper: ObjectMapper
) : ResearchRepository {
    private fun str(value: String) = AttributeValue.builder().s(value).build()
    private fun read(id: String) = client.getItem {
        it.tableName(table).key(mapOf("id" to str(id))).consistentRead(true)
    }.item()["payload"]?.s()

    override fun researchDay(day: String) = read("SPEND#$day")?.let { mapper.readValue(it, ResearchDay::class.java) }
    override fun control() = read("CONTROL")?.let { mapper.readValue(it, ResearchControl::class.java) }
        ?: ResearchControl()
    override fun run(id: String) = read("RUN#$id")?.let { mapper.readValue(it, ResearchRun::class.java) }

    private fun put(key: String, data: Any, version: Long? = null): Put.Builder {
        val json = mapper.writeValueAsString(data)
        check(json.toByteArray().size < 390_000) { "Research record too large" }
        val item = mutableMapOf("id" to str(key), "payload" to str(json))
        if (version != null) item["revision"] = str(version.toString())
        return Put.builder().tableName(table).item(item)
    }

    override fun ballot(key: String) = read(key)?.let { mapper.readValue(it, Ballot::class.java) } ?: Ballot()

    override fun ballots() = client.scanPaginator {
        it.tableName(table).consistentRead(true).filterExpression("begins_with(id, :prefix)")
            .expressionAttributeValues(mapOf(":prefix" to str("REVIEW#")))
    }.items().asSequence().map { item ->
        item.getValue("id").s() to mapper.readValue(item.getValue("payload").s(), Ballot::class.java)
    }

    override fun saveBallot(key: String, next: Ballot, control: ResearchControl) =
        transact(control, guarded(key, next, next.version))

    override fun commit(next: ResearchControl, run: ResearchRun?, day: ResearchDay?) =
        transact(next, run?.let { put("RUN#${it.id}", it).build() },
            day?.let { put("SPEND#${it.day}", it).build() })

    private fun guarded(key: String, data: Any, version: Long): Put {
        val guard = put(key, data, version)
        if (version == 1L) guard.conditionExpression("attribute_not_exists(id)")
        else guard.conditionExpression("#rev = :old")
            .expressionAttributeNames(mapOf("#rev" to "revision"))
            .expressionAttributeValues(mapOf(":old" to str((version - 1).toString())))
        return guard.build()
    }

    private fun transact(control: ResearchControl, extra: Put?, day: Put? = null): Boolean {
        val writes = listOfNotNull(guarded("CONTROL", control, control.version), extra, day)
            .map { TransactWriteItem.builder().put(it).build() }
        return try {
            client.transactWriteItems { it.transactItems(writes) }
            true
        } catch (ex: TransactionCanceledException) {
            if (ex.cancellationReasons().none { it.code() in setOf("ConditionalCheckFailed", "TransactionConflict") }) throw ex
            false
        }
    }
}
