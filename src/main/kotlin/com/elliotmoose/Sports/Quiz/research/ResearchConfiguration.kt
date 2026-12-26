package com.elliotmoose.Sports.Quiz.research

import com.elliotmoose.Sports.Quiz.common.storage.DynamoTables
import com.fasterxml.jackson.databind.ObjectMapper
import java.nio.file.Path
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty
import org.springframework.boot.context.properties.ConfigurationProperties
import org.springframework.boot.context.properties.EnableConfigurationProperties
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.core.io.ClassPathResource
import software.amazon.awssdk.services.dynamodb.DynamoDbClient

@ConfigurationProperties("quiz.research")
data class ResearchProperties(
    val enabled: Boolean = false,
    val directory: String = ".research",
    val table: String = "sports-quiz-research",
    val python: String = "python3",
    val worker: String = "scripts/research/main.py"
)

@Configuration
@ConditionalOnProperty("quiz.research.enabled", havingValue = "true")
@EnableConfigurationProperties(ResearchProperties::class)
class ResearchConfiguration {
    @Bean
    fun researchPool(mapper: ObjectMapper): ResearchPool {
        val players = ClassPathResource("data/faces/2026/nhl.json").inputStream.use { input ->
            mapper.readTree(input).map { ResearchAthlete(it["id"].asText(), it["name"].asText()) }
        }
        return ResearchPool(players)
    }

    @Bean
    @ConditionalOnProperty("quiz.storage", havingValue = "local")
    fun localResearchRepository(config: ResearchProperties, mapper: ObjectMapper): ResearchRepository =
        LocalResearchRepository(Path.of(config.directory), mapper)

    @Bean
    @ConditionalOnProperty("quiz.storage", havingValue = "dynamo")
    fun dynamoResearchRepository(config: ResearchProperties, client: DynamoDbClient, mapper: ObjectMapper,
                                tables: DynamoTables): ResearchRepository {
        tables.ensureSingleKeyTable(config.table)
        return DynamoResearchRepository(config.table, client, mapper)
    }
}
