package com.elliotmoose.Sports.Quiz.research

import com.elliotmoose.Sports.Quiz.common.storage.DynamoTables
import com.fasterxml.jackson.module.kotlin.jacksonObjectMapper
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable
import software.amazon.awssdk.auth.credentials.AwsBasicCredentials
import software.amazon.awssdk.auth.credentials.StaticCredentialsProvider
import software.amazon.awssdk.regions.Region
import software.amazon.awssdk.services.dynamodb.DynamoDbClient
import java.net.URI
import java.time.Clock
import java.time.Instant
import java.time.ZoneOffset
import java.util.UUID
import java.util.concurrent.Executors

@EnabledIfEnvironmentVariable(named = "DYNAMODB_TEST_ENDPOINT", matches = "http://(localhost|127\\.0\\.0\\.1):[0-9]+")
class ResearchDynamoTest {
    private fun hint(index: Int, id: String, text: String) =
        com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode()
            .put("index", index).put("athleteId", id).put("text", text)

    @Test
    fun replicasShareOneScheduleAndDurableCheckpoints() {
        val table = "research-test-${UUID.randomUUID()}"
        DynamoDbClient.builder().endpointOverride(URI.create(System.getenv("DYNAMODB_TEST_ENDPOINT")))
            .region(Region.EU_WEST_2)
            .credentialsProvider(StaticCredentialsProvider.create(AwsBasicCredentials.create("local", "local")))
            .build().use { client ->
                DynamoTables(client).ensureSingleKeyTable(table)
                try {
                    val pool = AthleteHints((1..50).map { ResearchSubject(it.toString(), "Player $it") })
                    val clock = Clock.fixed(Instant.parse("2026-12-26T12:00:00Z"), ZoneOffset.UTC)
                    val mapper = jacksonObjectMapper()
                    fun replica() = ResearchJobs(DynamoResearchRepository(table, client, mapper), clock, listOf(pool))
                    replica().configure(ResearchSettings(enabled = true))
                    val owner = Executors.newFixedThreadPool(4).use { workers ->
                        val attempts = (1..4).map {
                            workers.submit<Assignment?> { replica().apply { schedule() }.claim() }
                        }
                        attempts.mapNotNull { it.get() }.single()
                    }
                    val hold = Executors.newFixedThreadPool(4).use { workers ->
                        (1..4).map { workers.submit<String?> { replica().reserve(owner, SONNET_56) } }
                            .mapNotNull { it.get() }.single()
                    }
                    assertThat(replica().budget().usedMicros).isEqualTo(REQUEST_HOLD)
                    val usage = mapper.readTree("""{"input_tokens":100,"output_tokens":20,"server_tool_use":{"web_search_requests":1}}""")
                    replica().settle(hold, usage)
                    assertThat(replica().budget().usedMicros).isEqualTo(10_400L)
                    val hint = hint(0, "1", "test")
                    assertThat(replica().append(owner, hint)).isTrue()
                    assertThat(replica().analytics(1)).containsExactly(
                        ResearchMetrics("2026-12-26", 10400, 1, 0, 1, 0, 0,
                mapOf(SONNET_56 to ModelUsage(1, 100, 20, searches = 1)), mapOf("uncategorized" to CategoryMetrics(1, 0, 0))))
                    assertThat(replica().history()).hasSize(1)
                    assertThat(replica().cancel(owner.run.id).candidates).containsExactly(hint)
                    assertThat(replica().heartbeat(owner)).isFalse()
                } finally {
                    client.deleteTable { it.tableName(table) }
                }
            }
    }
}
