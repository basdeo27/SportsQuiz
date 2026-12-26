package com.elliotmoose.Sports.Quiz.quiz.model

data class QuizResponse(
    val quizId: String,
    val questions: List<QuizQuestion>,
    val year: Int? = null
) {
    companion object {
        fun from(quiz: Quiz): QuizResponse {
            val questions = quiz.questions.map {
                QuizQuestion(
                    id = it.id,
                    league = it.league,
                    logoUrl = it.logoUrl,
                    fullName = it.fullName,
                    hints = it.hints
                )
            }
            return QuizResponse(quiz.id, questions, quiz.year)
        }
    }
}
