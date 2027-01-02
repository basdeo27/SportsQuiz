package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.annotation.JsonIgnore
import org.springframework.http.HttpStatus
import com.fasterxml.jackson.annotation.JsonAlias
import com.fasterxml.jackson.databind.JsonNode

class ResearchError(val status: HttpStatus, message: String) : RuntimeException(message)

internal fun validate(condition: Boolean, message: String) {
    if (!condition) throw ResearchError(HttpStatus.BAD_REQUEST, message)
}

val standardDossier = linkedMapOf("quote_about" to 5, "quote_by" to 5, "moment" to 5,
    "season_stats" to 1, "game_stats" to 1, "image" to 5, "jersey" to 1, "trophies" to 1,
    "timeline" to 1, "social" to 1, "story" to 5)

data class ResearchSettings(
    val enabled: Boolean = false,
    val time: String = "06:00",
    val zone: String = "America/Toronto",
    @JsonAlias("athleteCount") val subjectCount: Int = 10,
    @JsonAlias("hintsPerAthlete") val candidatesPerSubject: Int = 8,
    val categories: Map<String, Int>? = null,
    val missingOnly: Boolean = true
) {
    fun checked(): ResearchSettings {
        validate(subjectCount in 1..50, "Choose 1–50 subjects")
        if (categories == null) validate(candidatesPerSubject in 1..10, "Choose 1–10 candidates each")
        else {
            validate(categories.values.all { it in 0..5 } &&
                candidatesPerSubject == categories.values.sum() && candidatesPerSubject > 0,
                "Choose 0–5 options per category and at least one option overall")
            validate(subjectCount * candidatesPerSubject <= 500, "Choose at most 500 options per batch")
        }
        validate(time.matches(Regex("([01][0-9]|2[0-3]):[0-5][0-9]")), "Use HH:mm")
        validate(zone in java.time.ZoneId.getAvailableZoneIds(), "Unknown time zone")
        return this
    }
}

data class ManualRequest(
    val requestId: java.util.UUID,
    @JsonAlias("athleteCount") val subjectCount: Int? = null,
    @JsonAlias("hintsPerAthlete") val candidatesPerSubject: Int? = null,
    val format: ResearchFormat = ResearchFormat(),
    val categories: Map<String, Int>? = null,
    val missingOnly: Boolean? = null,
    val athleteId: String? = null
)
data class ResearchSubject(val id: String, val name: String)
enum class RunStatus { QUEUED, RUNNING, FAILED, CANCELLED, COMPLETED, STOPPED }

// Defaults also describe records created before the format was persisted.
data class ResearchFormat(
    val contentType: String = "athlete_hint",
    val topic: String = "nhl",
    val schemaVersion: Int = 1
)

data class ResearchRun(
    val id: String,
    val createdAt: Long,
    val settings: ResearchSettings,
    @JsonAlias("athletes") val subjects: List<ResearchSubject>,
    val status: RunStatus = RunStatus.QUEUED,
    @JsonAlias("hints") val candidates: List<JsonNode> = emptyList(),
    val attempts: Int = 0,
    val error: String? = null,
    val failureAlertQueued: Boolean = false,
    val format: ResearchFormat = ResearchFormat(),
    val shortfalls: Map<String, Int> = emptyMap(),
    val plans: Map<String, Map<String, Int>> = emptyMap(),
    val gaps: Map<String, Map<String, Int>> = emptyMap(),
    val pausedDay: String? = null
) {
    // Votes always address the dense candidate list. Progress also includes skipped slots.
    @get:JsonIgnore val progress get() = candidates.size + shortfalls.values.sum()
    fun width(id: String) = plans[id]?.values?.sum() ?: settings.candidatesPerSubject
    @get:JsonIgnore val expected get() = subjects.sumOf { width(it.id) }
    @get:JsonIgnore val completedSubjects: Int get() {
        var left = progress
        return subjects.takeWhile { left -= width(it.id); left >= 0 }.size
    }
    fun summary() = RunSummary(id, createdAt, status, attempts, candidates.size, expected,
        completedSubjects, subjects.size, error, format)
}

data class RunSummary(val id: String, val createdAt: Long, val status: RunStatus, val attempts: Int,
    val candidatesGenerated: Int, val candidatesExpected: Int, val subjectsCompleted: Int, val subjectsRequested: Int,
    val error: String?, val format: ResearchFormat)

data class ResearchSchedule(
    val settings: ResearchSettings = ResearchSettings(),
    val cursor: Int = 0,
    val scheduledDate: String? = null
)

data class Lease(val token: String, val until: Long, val deadline: Long)
data class ResearchControl(
    val version: Long = 0,
    val settings: ResearchSettings = ResearchSettings(),
    val queue: List<String> = emptyList(),
    val recent: List<String> = emptyList(),
    val summaries: Map<String, RunSummary> = emptyMap(),
    val lease: Lease? = null,
    val cursor: Int = 0,
    val scheduledDate: String? = null,
    val reviewStatuses: Map<String, Map<String, ReviewStatus>> = emptyMap(),
    val legacyReviews: Set<String> = emptySet(),
    val approvalCounts: Map<String, Int> = emptyMap(),
    val categoryCounts: Map<String, Map<String, Int>> = emptyMap(),
    val approvalPolicy: String? = null,
    val schedules: Map<String, ResearchSchedule> = emptyMap(),
    val pendingMail: List<ResearchMail> = emptyList(),
    val budget: ResearchBudget? = null
) {
    // Preserve the original default schedule and its daily IDs across upgrades.
    fun schedule(key: String) = if (key == "default") ResearchSchedule(settings, cursor, scheduledDate)
        else schedules[key] ?: ResearchSchedule()

    fun withSchedule(key: String, value: ResearchSchedule) = if (key == "default")
        copy(settings = value.settings, cursor = value.cursor, scheduledDate = value.scheduledDate)
        else copy(schedules = schedules + (key to value))
}
