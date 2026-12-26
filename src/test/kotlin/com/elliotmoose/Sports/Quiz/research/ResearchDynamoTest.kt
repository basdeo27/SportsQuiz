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
    @Test
    fun replicasShareOneScheduleAndDurableCheckpoints() {
        val table = "research-test-${UUID.randomUUID()}"
        DynamoDbClient.builder().endpointOverride(URI.create(System.getenv("DYNAMODB_TEST_ENDPOINT")))
            .region(Region.EU_WEST_2)
            .credentialsProvider(StaticCredentialsProvider.create(AwsBasicCredentials.create("local", "local")))
            .build().use { client ->
                DynamoTables(client).ensureSingleKeyTable(table)
                try {
                    val pool = ResearchPool((1..50).map { ResearchAthlete(it.toString(), "Player $it") })
                    val clock = Clock.fixed(Instant.parse("2026-12-26T12:00:00Z"), ZoneOffset.UTC)
                    val mapper = jacksonObjectMapper()
                    fun replica() = ResearchJobs(DynamoResearchRepository(table, client, mapper), clock, pool)
                    replica().configure(ResearchSettings(enabled = true))
                    val owner = Executors.newFixedThreadPool(4).use { workers ->
                        val attempts = (1..4).map {
                            workers.submit<Assignment?> { replica().apply { schedule() }.claim() }
                        }
                        attempts.mapNotNull { it.get() }.single()
                    }
                    val hint = ResearchHint(0, "1", "test")
                    assertThat(replica().append(owner, hint)).isTrue()
                    assertThat(replica().history()).hasSize(1)
                    assertThat(replica().cancel(owner.run.id).hints).containsExactly(hint)
                    assertThat(replica().heartbeat(owner)).isFalse()
                } finally {
                    client.deleteTable { it.tableName(table) }
                }
            }
    }
}
