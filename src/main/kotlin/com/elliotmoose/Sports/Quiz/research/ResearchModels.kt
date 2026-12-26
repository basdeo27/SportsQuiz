package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.annotation.JsonIgnore
import org.springframework.http.HttpStatus

class ResearchError(val status: HttpStatus, message: String) : RuntimeException(message)

internal fun validate(condition: Boolean, message: String) {
    if (!condition) throw ResearchError(HttpStatus.BAD_REQUEST, message)
}

data class ResearchSettings(
    val enabled: Boolean = false,
    val time: String = "06:00",
    val zone: String = "America/Toronto",
    val athleteCount: Int = 10,
    val hintsPerAthlete: Int = 8
) {
    fun checked(): ResearchSettings {
        validate(athleteCount in 1..50 && hintsPerAthlete in 1..10, "Choose 1–50 athletes and 1–10 hints each")
        validate(time.matches(Regex("([01][0-9]|2[0-3]):[0-5][0-9]")), "Use HH:mm")
        validate(zone in java.time.ZoneId.getAvailableZoneIds(), "Unknown time zone")
        return this
    }
}

data class ManualRequest(val requestId: java.util.UUID, val athleteCount: Int? = null, val hintsPerAthlete: Int? = null)
data class ResearchAthlete(val id: String, val name: String)
data class ResearchHint(val index: Int, val athleteId: String, val text: String, val source: String? = null)
enum class RunStatus { QUEUED, RUNNING, FAILED, CANCELLED, COMPLETED }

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
    val athletes: List<ResearchAthlete>,
    val status: RunStatus = RunStatus.QUEUED,
    val hints: List<ResearchHint> = emptyList(),
    val attempts: Int = 0,
    val error: String? = null,
    val format: ResearchFormat = ResearchFormat()
) {
    @get:JsonIgnore val expected get() = athletes.size * settings.hintsPerAthlete
    fun summary() = RunSummary(id, createdAt, status, attempts, hints.size, expected,
        hints.size / settings.hintsPerAthlete, athletes.size, error, format)
}

data class RunSummary(val id: String, val createdAt: Long, val status: RunStatus, val attempts: Int,
    val hintsGenerated: Int, val hintsExpected: Int, val athletesCompleted: Int, val athletesRequested: Int,
    val error: String?, val format: ResearchFormat)

data class Lease(val token: String, val until: Long, val deadline: Long)
data class ResearchControl(
    val version: Long = 0,
    val settings: ResearchSettings = ResearchSettings(),
    val queue: List<String> = emptyList(),
    val recent: List<String> = emptyList(),
    val lease: Lease? = null,
    val cursor: Int = 0,
    val scheduledDate: String? = null
)
