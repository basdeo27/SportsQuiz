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
    fun control(): ResearchControl
    fun run(id: String): ResearchRun?
    /** Commit the new control version and optional run together, or return false on contention. */
    fun commit(next: ResearchControl, run: ResearchRun?): Boolean
}

class LocalResearchRepository(private val dir: Path, private val mapper: ObjectMapper) : ResearchRepository {
    data class Snapshot(val control: ResearchControl, val runs: Map<String, ResearchRun>)
    private val file = dir.resolve("jobs.json")
    private companion object { val monitor = Any() }

    init { Files.createDirectories(dir) }

    private fun read() = if (Files.exists(file)) mapper.readValue(file.toFile(), Snapshot::class.java)
        else Snapshot(ResearchControl(), emptyMap())

    override fun control() = read().control
    override fun run(id: String) = read().runs[id]

    override fun commit(next: ResearchControl, run: ResearchRun?): Boolean = synchronized(monitor) {
        FileChannel.open(dir.resolve("jobs.lock"), CREATE, WRITE).use { channel ->
            channel.lock().use {
                val old = read()
                if (next.version != old.control.version + 1) return false
                val tmp = dir.resolve("jobs.tmp")
                val runs = if (run == null) old.runs else old.runs + (run.id to run)
                mapper.writeValue(tmp.toFile(), Snapshot(next, runs))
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

    override fun control() = read("CONTROL")?.let { mapper.readValue(it, ResearchControl::class.java) }
        ?: ResearchControl()
    override fun run(id: String) = read("RUN#$id")?.let { mapper.readValue(it, ResearchRun::class.java) }

    private fun put(key: String, data: Any): Put.Builder {
        val json = mapper.writeValueAsString(data)
        check(json.toByteArray().size < 390_000) { "Research record too large" }
        val item = mutableMapOf("id" to str(key), "payload" to str(json))
        if (data is ResearchControl) item["revision"] = str(data.version.toString())
        return Put.builder().tableName(table).item(item)
    }

    override fun commit(next: ResearchControl, run: ResearchRun?): Boolean {
        val control = put("CONTROL", next)
        if (next.version == 1L) control.conditionExpression("attribute_not_exists(id)")
        else control.conditionExpression("#rev = :old")
            .expressionAttributeNames(mapOf("#rev" to "revision"))
            .expressionAttributeValues(mapOf(":old" to str((next.version - 1).toString())))
        val writes = mutableListOf(TransactWriteItem.builder().put(control.build()).build())
        if (run != null) writes += TransactWriteItem.builder().put(put("RUN#${run.id}", run).build()).build()
        return try {
            client.transactWriteItems { it.transactItems(writes) }
            true
        } catch (ex: TransactionCanceledException) {
            if (ex.cancellationReasons().none { it.code() in setOf("ConditionalCheckFailed", "TransactionConflict") }) throw ex
            false
        }
    }
}
