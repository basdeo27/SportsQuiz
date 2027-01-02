package com.elliotmoose.Sports.Quiz.quiz

import com.elliotmoose.Sports.Quiz.quiz.model.defaultRosterYear
import com.elliotmoose.Sports.Quiz.quiz.model.*
import com.elliotmoose.Sports.Quiz.quiz.repository.LocalQuizRepository
import com.fasterxml.jackson.module.kotlin.jacksonObjectMapper
import org.assertj.core.api.Assertions.assertThat
import org.assertj.core.api.Assertions.assertThatThrownBy
import org.junit.jupiter.api.Test

class FaceSeasonTest {
    private val mapper = jacksonObjectMapper()
    private val repository = LocalQuizRepository(mapper)

    @Test
    fun `catalog exposes supported years and excludes internal paths`() {
        val seasons = repository.getFaceSeasons()
        assertThat(seasons.map { it.year }).containsExactly(2026, 2025)
        assertThat(seasons.defaultRosterYear(2025)).isEqualTo(2025)
        assertThat(seasons.defaultRosterYear(2027)).isEqualTo(2026)
        assertThat(seasons.map { it.label }).containsExactly("2026", "2025")
        assertThat(seasons.first().leagues).containsExactly(League.NBA, League.NHL, League.MLB, League.NFL, League.EPL)
        assertThat(mapper.writeValueAsString(seasons)).doesNotContain("directory")
    }

    @Test
    fun `season selection changes team membership without altering the original archive`() {
        val old = repository.getQuestions(setOf(League.NBA), QuizType.FACE, QuizDifficulty.HARD, year = 2025)
        val current = repository.getQuestions(setOf(League.NBA), QuizType.FACE, QuizDifficulty.HARD, year = 2026)
        assertThat(old.single { it.fullName == "Paul George" }.teamId).isEqualTo("nba-philadelphia-76ers")
        assertThat(current.single { it.fullName == "Paul George" }.teamId).isEqualTo("nba-boston-celtics")
        assertThat(current).hasSize(527)
        assertThat(current.single { it.fullName == "LeBron James" }.teamId).isEqualTo("nba-philadelphia-76ers")
        assertThat(current.single { it.fullName == "Cody Williams" }.teamId).isEqualTo("nba-minnesota-timberwolves")
        assertThat(current.single { it.fullName == "Josh Green" }.teamId).isEqualTo("nba-utah-jazz")
        assertThat(current.map { it.id }).doesNotHaveDuplicates()
        assertThat(repository.getQuestions(setOf(League.NBA), QuizType.FACE, QuizDifficulty.HARD)).isEqualTo(current)
    }

    @Test
    fun `team choices and questions both use selected year`() {
        val teams = repository.getFaceTeamOptions(year = 2026)
        assertThat(teams).hasSize(144)
        assertThat(teams.sumOf { it.playerCount }).isEqualTo(4425)
        val questions = repository.getQuestions(emptySet(), QuizType.FACE, QuizDifficulty.EASY,
            teamIds = setOf("nba-boston-celtics"), year = 2026)
        assertThat(questions).hasSize(17)
        assertThat(questions.map { it.teamId }).containsOnly("nba-boston-celtics")
        assertThat(questions.map { it.fullName }).contains("Paul George", "Mitchell Robinson", "Chris Cenac Jr.", "Dillon Mitchell")
    }

    @Test
    fun `unavailable years leagues and stale team selections never fall back to old data`() {
        assertThatThrownBy { repository.getFaceTeamOptions(year = 2024) }
            .isInstanceOf(InvalidQuizRequestException::class.java)
        assertThatThrownBy { repository.getQuestions(setOf(League.NBA), QuizType.FACE, QuizDifficulty.HARD, teamIds = setOf("nhl-toronto-maple-leafs"), year = 2026) }
            .isInstanceOf(InvalidQuizRequestException::class.java)
        assertThatThrownBy { repository.getQuestions(emptySet(), QuizType.FACE, QuizDifficulty.HARD,
            teamIds = setOf("nba-no-such-team"), year = 2026) }
            .isInstanceOf(InvalidQuizRequestException::class.java)
    }

    @Test
    fun `league difficulty uses curated eligibility within selected year`() {
        val easy = repository.getQuestions(setOf(League.NBA), QuizType.FACE, QuizDifficulty.EASY, year = 2026)
        assertThat(easy).hasSize(70)
        val medium = repository.getQuestions(setOf(League.NBA), QuizType.FACE, QuizDifficulty.MEDIUM, year = 2026)
        assertThat(easy).isEqualTo(medium)
        assertThat(easy.map { it.fullName }).contains("LeBron James", "Stephen Curry", "Ben Simmons")
    }
    @Test
    fun `EPL squads use the promoted clubs and current player assignments`() {
        val leagues = setOf(League.EPL)
        val teams = repository.getFaceTeamOptions(leagues, year = 2026)
        assertThat(teams).hasSize(20)
        assertThat(teams.map { it.teamId })
            .contains("epl-coventry-city", "epl-hull-city", "epl-ipswich-town")
            .doesNotContain("epl-burnley", "epl-west-ham-united", "epl-wolverhampton-wanderers")
        val players = repository.getQuestions(leagues, QuizType.FACE, QuizDifficulty.HARD, year = 2026)
        assertThat(players).hasSize(618)
        assertThat(players.map { it.id }).doesNotHaveDuplicates()
        assertThat(players.single { it.id == "pl-439509" }.teamId).isEqualTo("epl-arsenal")
        assertThat(repository.getQuestions(leagues, QuizType.FACE, QuizDifficulty.EASY, year = 2026))
            .hasSize(22)
    }

    @Test
    fun `MLB story hints follow roster IDs with team fallback in both years`() {
        for (year in listOf(2025, 2026)) {
            val players = repository.getQuestions(setOf(League.MLB), QuizType.FACE, QuizDifficulty.HARD, year = year)
            val hints = players.single { it.fullName == "Shohei Ohtani" }.hints
            assertThat(hints.getValue(QuizDifficulty.EASY).single()).contains("World Baseball Classic")
            assertThat(hints.getValue(QuizDifficulty.MEDIUM).single()).contains("Detroit")
            assertThat(hints.getValue(QuizDifficulty.HARD).single()).contains("Oakland")
            assertThat(players.any { it.hints.getValue(QuizDifficulty.HARD).single().startsWith("Think about") }).isTrue()
        }
    }

    @Test
    fun `NHL story hints follow the player in both years with team fallback`() {
        for (year in listOf(2025, 2026)) {
            val players = repository.getQuestions(setOf(League.NHL), QuizType.FACE, QuizDifficulty.HARD, year = year)
            val hints = players.single { it.fullName == "Sidney Crosby" }.hints
            assertThat(hints.getValue(QuizDifficulty.EASY).single()).contains("Golden Goal")
            assertThat(hints.getValue(QuizDifficulty.MEDIUM).single()).contains("Winter Classic")
            assertThat(hints.getValue(QuizDifficulty.HARD).single()).contains("dryer")
        }
        assertThat(repository.getQuestions(setOf(League.NBA), QuizType.FACE, QuizDifficulty.HARD, year = 2026)
            .first().hints.getValue(QuizDifficulty.HARD).single()).startsWith("Think about")
    }

    @Test
    fun `NHL uses the 2026-27 teams and keeps both Vancouver Petterssons`() {
        val leagues = setOf(League.NHL)
        val teams = repository.getFaceTeamOptions(leagues, year = 2026)
        assertThat(teams).hasSize(32)
        assertThat(teams.map { it.teamId }).contains("nhl-utah-mammoth").doesNotContain("nhl-arizona-coyotes")
        val players = repository.getQuestions(leagues, QuizType.FACE, QuizDifficulty.HARD, year = 2026)
        assertThat(players).hasSize(816)
        assertThat(players.map { it.id }).doesNotHaveDuplicates()
        assertThat(players.filter { it.teamId == "nhl-vancouver-canucks" && it.fullName.endsWith("Pettersson") }
            .map { it.id }).containsExactlyInAnyOrder("5238086", "4233566")
        assertThat(repository.getQuestions(leagues, QuizType.FACE, QuizDifficulty.EASY, year = 2026))
            .hasSize(85)
    }

    @Test
    fun `NFL active rosters cover every team and distinguish namesakes`() {
        val leagues = setOf(League.NFL)
        assertThat(repository.getFaceTeamOptions(leagues, year = 2026)).hasSize(32)
        val players = repository.getQuestions(leagues, QuizType.FACE, QuizDifficulty.HARD, year = 2026)
        assertThat(players).hasSize(1689)
        assertThat(players.map { it.id }).doesNotHaveDuplicates()
        assertThat(players.filter { it.fullName == "Justin Jefferson" }.map { it.teamId })
            .containsExactlyInAnyOrder("nfl-cleveland-browns", "nfl-minnesota-vikings")
        assertThat(repository.getQuestions(leagues, QuizType.FACE, QuizDifficulty.EASY, year = 2026))
            .hasSize(168)
    }

    @Test
    fun `MLB season has all teams and keeps same name players and league identities distinct`() {
        val teams = repository.getFaceTeamOptions(setOf(League.MLB), year = 2026)
        assertThat(teams).hasSize(30)
        val players = repository.getQuestions(setOf(League.MLB), QuizType.FACE, QuizDifficulty.HARD, year = 2026)
        assertThat(players).hasSize(775)
        assertThat(players.map { it.id }).doesNotHaveDuplicates()
        assertThat(players.filter { it.fullName == "Max Muncy" }.map { it.id })
            .containsExactlyInAnyOrder("33303", "4872686")
        assertThat(players.single { it.fullName == "Tarik Skubal" }.teamId).isEqualTo("mlb-los-angeles-dodgers")
        assertThat(players.single { it.id == "38851" }.teamId).isEqualTo("mlb-st-louis-cardinals")
        assertThat(players.single { it.id == "5265417" }.teamId).isEqualTo("mlb-los-angeles-angels")
        assertThat(players.single { it.id == "33247" }.fullName).isEqualTo("Ryan McMahon")
        assertThat(players.single { it.id == "fox-mlb-5539" }.fullName).isEqualTo("Gerrit Cole")
        assertThat(teams.single { it.teamId == "mlb-oakland-athletics" }.teamName).isEqualTo("Athletics")
    }

    @Test
    fun `Dynamo results retain roster year and read older results without it`() {
        val client = org.mockito.Mockito.mock(software.amazon.awssdk.services.dynamodb.DynamoDbClient::class.java)
        val results = com.elliotmoose.Sports.Quiz.results.repository.DynamoResultRepository(
            client, com.elliotmoose.Sports.Quiz.quiz.properties.QuizDynamoProperties())
        val result = com.elliotmoose.Sports.Quiz.results.model.QuizResult(
            quizId = "year-test", userId = "tester", quizType = QuizType.FACE,
            difficulty = QuizDifficulty.HARD, leagues = setOf(League.NBA),
            totalQuestions = 1, correctCount = 1, incorrectCount = 0, skippedCount = 0,
            elapsedSeconds = 10, score = 100, completedAtMillis = 1000, year = 2026)
        results.saveResult(result)
        val capture = org.mockito.ArgumentCaptor.forClass(software.amazon.awssdk.services.dynamodb.model.PutItemRequest::class.java)
        org.mockito.Mockito.verify(client).putItem(capture.capture())
        val item = capture.value.item()
        assertThat(item["year"]?.n()).isEqualTo("2026")
        org.mockito.Mockito.`when`(client.query(org.mockito.ArgumentMatchers.any(software.amazon.awssdk.services.dynamodb.model.QueryRequest::class.java)))
            .thenReturn(software.amazon.awssdk.services.dynamodb.model.QueryResponse.builder().items(item).build())
            .thenReturn(software.amazon.awssdk.services.dynamodb.model.QueryResponse.builder().items(item - "year").build())
        assertThat(results.getResults("tester", 10, null).single().year).isEqualTo(2026)
        assertThat(results.getResults("tester", 10, null).single().year).isNull()
    }

}
