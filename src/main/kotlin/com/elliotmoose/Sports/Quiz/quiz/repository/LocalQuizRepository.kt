package com.elliotmoose.Sports.Quiz.quiz.repository

import com.elliotmoose.Sports.Quiz.quiz.model.FaceSeasonOption
import com.elliotmoose.Sports.Quiz.quiz.model.defaultRosterYear
import com.elliotmoose.Sports.Quiz.quiz.InvalidQuizRequestException
import com.elliotmoose.Sports.Quiz.quiz.model.League
import com.elliotmoose.Sports.Quiz.quiz.model.Question
import com.elliotmoose.Sports.Quiz.quiz.model.FaceEntry
import com.elliotmoose.Sports.Quiz.quiz.model.FaceTeamOption
import com.elliotmoose.Sports.Quiz.quiz.model.HintUtils
import com.elliotmoose.Sports.Quiz.quiz.model.QuizDifficulty
import com.elliotmoose.Sports.Quiz.quiz.model.QuizType
import com.elliotmoose.Sports.Quiz.quiz.model.TeamEntry
import com.fasterxml.jackson.core.type.TypeReference
import com.fasterxml.jackson.databind.ObjectMapper
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty
import org.springframework.core.io.ClassPathResource
import org.springframework.stereotype.Service


@Service
@ConditionalOnProperty(prefix = "quiz.questions", name = ["storage"], havingValue = "local", matchIfMissing = true)
class LocalQuizRepository(private val objectMapper: ObjectMapper) : QuestionRepository {

    private val teamsData: Map<League, List<TeamEntry>> by lazy { loadTeamsData() }
    private val seasons: List<FaceSeasonOption> by lazy {
        ClassPathResource("data/faces/seasons.json").inputStream.use {
            objectMapper.readValue(it, object : TypeReference<List<FaceSeasonOption>>() {})
        }
    }
    // Hints follow player IDs across seasons and survive roster regeneration.
    private val playerHints by lazy {
        listOf(League.NHL, League.MLB).associateWith { league ->
            ClassPathResource("data/faces/hints/${league.name.lowercase()}.json").inputStream.use {
                objectMapper.readValue(it, object : TypeReference<Map<String, Map<QuizDifficulty, List<String>>>>() {})
            }
        }
    }

    private fun faceHints(league: League, face: FaceEntry): Map<QuizDifficulty, List<String>> {
        playerHints[league]?.get(face.id)?.let { return it }
        return HintUtils.buildFaceHints(face.team)
    }

    private val facesByYear = java.util.concurrent.ConcurrentHashMap<Int, Map<League, List<FaceEntry>>>()

    override fun getFaceSeasons(): List<FaceSeasonOption> = seasons.sortedByDescending { it.year }

    private fun facesForYear(year: Int?): Map<League, List<FaceEntry>> {
        val selectedYear = year ?: seasons.defaultRosterYear()
        val season = seasons.singleOrNull { it.year == selectedYear }
            ?: throw InvalidQuizRequestException("Face rosters are not available for year $selectedYear.")
        return facesByYear.computeIfAbsent(season.year) { loadFacesData(season) }
    }

    override fun getQuestions(
        leagues: Set<League>,
        type: QuizType,
        difficulty: QuizDifficulty,
        teamIds: Set<String>,
        year: Int?
    ): List<Question> {
        return when (type) {
            QuizType.LOGO -> leagues.flatMap { league ->
                teamsData[league].orEmpty().map { team ->
                    Question(
                        id = team.id,
                        league = league,
                        logoUrl = team.logoUrl,
                        fullName = team.name,
                        hints = HintUtils.resolveLogoHints(team.name, team.hints, team.hint),
                        correctAnswers = (team.answers + team.name).toSet()
                    )
                }
            }
            QuizType.FACE -> {
                val facesData = facesForYear(year)
                if (leagues.any { it !in facesData }) {
                    throw InvalidQuizRequestException("One or more selected leagues have no face rosters for this year.")
                }
                if (teamIds.isNotEmpty()) {
                    val availableTeamIds = facesData.filterKeys { leagues.isEmpty() || it in leagues }
                        .values.flatten().map { it.teamId }.toSet()
                    if (!availableTeamIds.containsAll(teamIds)) {
                        throw InvalidQuizRequestException("One or more selected teams have no face rosters for this year and leagues.")
                    }
                }
                val includedLeagues = if (leagues.isEmpty() && teamIds.isNotEmpty()) {
                    facesData.keys
                } else {
                    leagues
                }

                includedLeagues.flatMap { league ->
                facesData[league].orEmpty()
                    .asSequence()
                    .filter { face ->
                        teamIds.isEmpty() || teamIds.contains(face.teamId)
                    }
                    .filter { face ->
                        teamIds.isNotEmpty() ||
                            difficulty == QuizDifficulty.HARD ||
                            face.isAllStar
                    }
                    .map { face ->
                        Question(
                            id = face.id,
                            league = league,
                            logoUrl = face.headshotUrl,
                            fullName = face.name,
                            teamId = face.teamId,
                            hints = faceHints(league, face),
                            correctAnswers = (face.answers + face.name).toSet()
                        )
                    }
                    .toList()
            }
            }
        }
    }

    override fun getFaceTeamOptions(leagues: Set<League>, year: Int?): List<FaceTeamOption> {
        val facesData = facesForYear(year)
        val includedLeagues = if (leagues.isEmpty()) {
            facesData.keys
        } else {
            facesData.keys.intersect(leagues)
        }

        return includedLeagues
            .flatMap { league ->
                facesData[league].orEmpty()
                    .groupBy { face -> face.teamId to face.team }
                    .map { (teamKey, teamFaces) ->
                        FaceTeamOption(
                            teamId = teamKey.first,
                            teamName = teamKey.second,
                            league = league,
                            playerCount = teamFaces.size,
                            allStarCount = teamFaces.count { it.isAllStar }
                        )
                    }
            }
            .sortedWith(compareBy<FaceTeamOption>({ it.league.name }, { it.teamName }))
    }

    private fun loadTeamsData(): Map<League, List<TeamEntry>> {
        return League.entries.associateWith { league ->
            val resource = ClassPathResource("data/logos/${league.name.lowercase()}.json")
            objectMapper.readValue(resource.inputStream, object : TypeReference<List<TeamEntry>>() {})
        }
    }

    private fun loadFacesData(season: FaceSeasonOption): Map<League, List<FaceEntry>> {
        return season.leagues.associateWith { league ->
            val resource = ClassPathResource("data/faces/${season.directory}${league.name.lowercase()}.json")
            resource.inputStream.use {
                objectMapper.readValue(it, object : TypeReference<List<FaceEntry>>() {})
            }
        }
    }
}
