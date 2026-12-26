package com.elliotmoose.Sports.Quiz.quiz.repository

import com.elliotmoose.Sports.Quiz.quiz.model.FaceSeasonOption
import com.elliotmoose.Sports.Quiz.quiz.model.FaceTeamOption
import com.elliotmoose.Sports.Quiz.quiz.model.League
import com.elliotmoose.Sports.Quiz.quiz.model.Question
import com.elliotmoose.Sports.Quiz.quiz.model.QuizDifficulty
import com.elliotmoose.Sports.Quiz.quiz.model.QuizType

interface QuestionRepository {
    fun getQuestions(
        leagues: Set<League>,
        type: QuizType,
        difficulty: QuizDifficulty,
        teamIds: Set<String> = emptySet(),
        year: Int? = null
    ): List<Question>

    fun getFaceTeamOptions(leagues: Set<League> = emptySet(), year: Int? = null): List<FaceTeamOption>

    fun getFaceSeasons(): List<FaceSeasonOption> = emptyList()
}
