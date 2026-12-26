package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.databind.JsonNode

data class Selection(val subjects: List<ResearchSubject>, val nextCursor: Int)

interface ResearchHandler {
    val format: ResearchFormat
    val scheduleKey: String
    fun validateSettings(settings: ResearchSettings) {}
    fun select(settings: ResearchSettings, cursor: Int, approvals: Map<String, Int> = emptyMap()): Selection
    val emptyMessage: String get() = "No eligible subjects in this pool."
    fun eligible(run: ResearchRun, approvals: Map<String, Int>) = true
    fun workerFields(run: ResearchRun): Map<String, Any>
    fun validateCandidate(run: ResearchRun, candidate: JsonNode)
    fun complete(run: ResearchRun): Boolean = run.candidates.size == run.expected
}
