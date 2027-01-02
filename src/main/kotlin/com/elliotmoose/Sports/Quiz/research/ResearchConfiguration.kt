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
    val worker: String = "scripts/research/main.py",
    val approvalPercent: Int = 60,
    val reminderHours: Int = 0,
    val minimumResponses: Int = 1
) {
    init {
        require(reminderHours in 0..720)
        require(approvalPercent in 1..100 && minimumResponses >= 1) { "Invalid research approval policy" }
    }
}

@Configuration
@ConditionalOnProperty("quiz.research.enabled", havingValue = "true")
@EnableConfigurationProperties(ResearchProperties::class)
class ResearchConfiguration {
    @Bean
    fun athleteRosters(mapper: ObjectMapper) = AthleteRosters(mapper)

    @Bean fun nhlHints(rosters: AthleteRosters) = rosters.single("nhl")
    @Bean fun nbaHints(rosters: AthleteRosters) = rosters.single("nba")
    @Bean fun mlbHints(rosters: AthleteRosters) = rosters.single("mlb")
    @Bean fun nflHints(rosters: AthleteRosters) = rosters.single("nfl")
    @Bean fun eplHints(rosters: AthleteRosters) = rosters.single("epl")
    @Bean fun mixedHints(rosters: AthleteRosters) = rosters.mixed()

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

class AthleteRosters(mapper: ObjectMapper) {
    private val leagues = listOf("nhl", "nba", "mlb", "nfl", "epl")
    private val stars = mutableSetOf<String>()
    private val pools = leagues.associateWith { league ->
        ClassPathResource("data/faces/2026/$league.json").inputStream.use { input ->
            mapper.readTree(input).map {
                val id = it["id"].asText()
                if (it.required("isAllStar").asBoolean()) stars.add("$league:$id")
                ResearchSubject(id, it["name"].asText())
            }.also { players -> require(players.isNotEmpty() && players.distinctBy { it.id }.size == players.size) }
        }
    }

    fun single(league: String) = AthleteHints(league, mapOf(league to pools.getValue(league)), stars)
    fun mixed() = AthleteHints("all", pools, stars)
}
