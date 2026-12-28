package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.databind.JsonNode

data class Selection(val subjects: List<ResearchSubject>, val nextCursor: Int,
                     val plans: Map<String, Map<String, Int>> = emptyMap())

interface ResearchHandler {
    val format: ResearchFormat
    val scheduleKey: String
    fun validateSettings(settings: ResearchSettings) {
        validate(settings.categories == null, "This format does not support categories")
    }
    fun plan(settings: ResearchSettings, cursor: Int, control: ResearchControl, target: String?): Selection {
        validate(target == null, "This format does not support targeted research")
        return select(settings, cursor, control.approvalCounts)
    }
    fun recordGap(run: ResearchRun, event: JsonNode): ResearchRun = error("Unexpected gap")
    fun select(settings: ResearchSettings, cursor: Int, approvals: Map<String, Int> = emptyMap()): Selection
    val emptyMessage: String get() = "No eligible subjects in this pool."
    fun eligible(run: ResearchRun, approvals: Map<String, Int>) = true
    fun workerFields(run: ResearchRun): Map<String, Any>
    fun validateCandidate(run: ResearchRun, candidate: JsonNode)
    fun complete(run: ResearchRun): Boolean = run.candidates.size == run.expected
}
