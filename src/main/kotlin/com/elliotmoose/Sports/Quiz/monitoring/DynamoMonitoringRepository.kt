package com.elliotmoose.Sports.Quiz.monitoring

import com.elliotmoose.Sports.Quiz.common.monitoring.CompletionType
import com.elliotmoose.Sports.Quiz.common.storage.DynamoTables
import org.springframework.boot.ApplicationArguments
import org.springframework.boot.ApplicationRunner
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty
import org.springframework.stereotype.Repository
import software.amazon.awssdk.services.dynamodb.DynamoDbClient
import software.amazon.awssdk.services.dynamodb.model.*

@Repository
@ConditionalOnProperty(prefix = "quiz", name = ["storage"], havingValue = "dynamo")
class DynamoMonitoringRepository(private val client: DynamoDbClient, private val properties: MonitoringProperties,
    private val tables: DynamoTables) : MonitoringRepository, ApplicationRunner {
    override fun run(args: ApplicationArguments) { tables.ensureSingleKeyTable(properties.tableName) }
    override fun readBuckets(keys: List<String>): Map<String, Map<String, Long>> {
        val table = properties.tableName
        val query = KeysAndAttributes.builder().keys(keys.map { mapOf("id" to s(it)) }).build()
        val result = client.batchGetItem { it.requestItems(mapOf(table to query)) }
        check(result.unprocessedKeys().isEmpty()) { "Incomplete dashboard read" }
        return result.responses()[table].orEmpty().associate { row ->
            row.getValue("id").s() to row.filterValues { it.n() != null }.mapValues { it.value.n().toLong() }
        }
    }

    private fun update(key: String, counts: Map<String, Long>, at: Long? = null): Update {
        val names = counts.keys.withIndex().associate { "#c${it.index}" to it.value }
        val values = counts.values.withIndex().associate { ":v${it.index}" to n(it.value) }.toMutableMap()
        val prefix = if (at == null) "" else {
            values[":at"] = n(at)
            "SET trackingSinceMillis = if_not_exists(trackingSinceMillis, :at) "
        }
        return Update.builder().tableName(properties.tableName).key(mapOf("id" to s(key)))
            .updateExpression(prefix + "ADD " + names.keys.indices.joinToString(", ") { "#c$it :v$it" })
            .expressionAttributeNames(names).expressionAttributeValues(values).build()
    }

    override fun add(key: String, counts: Map<String, Long>) {
        val change = update(key, counts)
        client.updateItem { it.tableName(change.tableName()).key(change.key()).updateExpression(change.updateExpression())
            .expressionAttributeNames(change.expressionAttributeNames()).expressionAttributeValues(change.expressionAttributeValues()) }
    }

    override fun completed(id: String, type: CompletionType, date: String, at: Long, dimensions: Map<String, Long>) {
        val counts = dimensions + (type.name to 1L)
        fun increment(key: String, values: Map<String, Long>) =
            TransactWriteItem.builder().update(update(key, values, at)).build()
        try {
            client.transactWriteItems(TransactWriteItemsRequest.builder().transactItems(
                TransactWriteItem.builder().put(Put.builder().tableName(properties.tableName)
                    .item(mapOf("id" to s("EVENT#$id"))).conditionExpression("attribute_not_exists(id)").build()).build(),
                increment("TOTAL", mapOf(type.name to 1L)), increment("DAY#$date", counts), increment(hourKey(at), counts)
            ).build())
        } catch (ex: TransactionCanceledException) {
            if (ex.cancellationReasons().firstOrNull()?.code() != "ConditionalCheckFailed") throw ex
        }
    }
    override fun error(date: String, method: String, route: String, status: Int) {
        client.updateItem { it.tableName(properties.tableName).key(mapOf("id" to s("ERRORS#$date")))
            .updateExpression("ADD #endpoint :one")
            .expressionAttributeNames(mapOf("#endpoint" to "$method|$route|$status"))
            .expressionAttributeValues(mapOf(":one" to n(1))) }
    }
    override fun summary(date: String): MonitoringSummary {
        fun read(key: String) = client.getItem(GetItemRequest.builder().tableName(properties.tableName)
            .key(mapOf("id" to s(key))).consistentRead(true).build()).item()
        fun counts(item: Map<String, AttributeValue>) = CompletionType.entries.associate { it.name to (item[it.name]?.n()?.toLong() ?: 0) }
        val total = read("TOTAL"); val daily = read("DAY#$date"); val errors = read("ERRORS#$date")
        val all = counts(total)
        return MonitoringSummary(date, total["trackingSinceMillis"]?.n()?.toLong(), all.values.sum(), all, counts(daily),
            errors.filterKeys { it.contains('|') }.map { (key, value) -> val parts = key.split('|'); EndpointErrorCount(parts[0], parts[1], parts[2].toInt(), value.n().toLong()) }.sortedByDescending { it.count })
    }
    private fun s(value: String) = AttributeValue.builder().s(value).build()
    private fun n(value: Long) = AttributeValue.builder().n(value.toString()).build()
}
