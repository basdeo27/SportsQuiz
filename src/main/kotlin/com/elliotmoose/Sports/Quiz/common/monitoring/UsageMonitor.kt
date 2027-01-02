package com.elliotmoose.Sports.Quiz.common.monitoring

enum class CompletionType { LOGO, FACE, DAILY_RANKED, DAILY_PRACTICE }
interface UsageMonitor {
    fun quizCompleted(id: String, type: CompletionType, completedAtMillis: Long)
    fun quizResult(id: String, type: CompletionType, at: Long, dimensions: Map<String, Long>) =
        quizCompleted(id, type, at)
    fun requestFinished(status: Int, millis: Long, research: Boolean = false) {}
    fun endpointError(method: String, route: String, status: Int)
}
