package com.elliotmoose.Sports.Quiz.results

import com.elliotmoose.Sports.Quiz.results.model.QuizResult
import com.elliotmoose.Sports.Quiz.results.model.QuizResultsResponse
import com.elliotmoose.Sports.Quiz.results.repository.ResultRepository
import org.springframework.stereotype.Service
import com.elliotmoose.Sports.Quiz.common.monitoring.UsageMonitor
import com.elliotmoose.Sports.Quiz.common.monitoring.CompletionType

@Service
class ResultsService(
    private val resultRepository: ResultRepository,
    private val monitoring: UsageMonitor
) {
    fun getResults(userId: String, limit: Int, before: Long?): QuizResultsResponse {
        val fetched = resultRepository.getResults(userId, limit + 1, before)
        val hasMore = fetched.size > limit
        return QuizResultsResponse(results = fetched.take(limit), hasMore = hasMore)
    }

    fun saveResult(result: QuizResult) {
        resultRepository.saveResult(result)
        monitoring.quizResult("QUIZ#${result.quizId}", CompletionType.valueOf(result.quizType.name),
            result.completedAtMillis, mapOf(
                "difficulty_${result.difficulty.name}" to 1L,
                "league_${result.leagues.singleOrNull()?.name ?: "MIXED"}" to 1L,
                "scored" to 1L, "points" to result.score.toLong()
            ))
    }
}

class InvalidResultsRequestException(message: String) : RuntimeException(message)
