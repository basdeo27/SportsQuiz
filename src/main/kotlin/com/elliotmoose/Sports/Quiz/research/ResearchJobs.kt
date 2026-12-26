package com.elliotmoose.Sports.Quiz.research

import java.time.Clock
import java.time.LocalTime
import java.time.ZoneId
import java.util.UUID
import org.springframework.http.HttpStatus.*
import org.springframework.stereotype.Service
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty

data class Assignment(val run: ResearchRun, val token: String)

@Service
@ConditionalOnProperty("quiz.research.enabled", havingValue = "true")
class ResearchJobs(
    private val repo: ResearchRepository,
    private val clock: Clock,
    private val pool: ResearchPool
) {
    private data class Change<T>(val result: T, val control: ResearchControl? = null, val run: ResearchRun? = null)

    private fun <T> update(action: (ResearchControl) -> Change<T>): T {
        repeat(12) {
            val current = repo.control()
            val change = action(current)
            val next = change.control ?: return change.result
            if (repo.commit(next.copy(version = current.version + 1), change.run)) return change.result
            Thread.sleep((5L..40L).random())
        }
        throw ResearchError(SERVICE_UNAVAILABLE, "Concurrent updates. Retry with the same request ID.")
    }

    fun settings() = repo.control().settings
    fun configure(value: ResearchSettings) = update { Change(value.checked(), it.copy(settings = value)) }
    fun get(id: String) = repo.run(id) ?: throw ResearchError(NOT_FOUND, "Unknown research run")
    fun history() = repo.control().recent.map { get(it).summary() }

    private fun ResearchControl.enqueue(run: ResearchRun): ResearchControl {
        if (queue.size >= 100) throw ResearchError(CONFLICT, "Research queue full")
        return copy(queue = queue + run.id, recent = (listOf(run.id) + recent).distinct().take(100))
    }

    private fun create(c: ResearchControl, id: String, settings: ResearchSettings): Change<ResearchRun> {
        val athletes = List(settings.checked().athleteCount) { pool.players[(c.cursor + it) % pool.players.size] }
        val run = ResearchRun(id, clock.millis(), settings, athletes)
        return Change(run, c.enqueue(run).copy(cursor = (c.cursor + athletes.size) % pool.players.size), run)
    }

    fun manual(request: ManualRequest) = update { c ->
        val id = "manual-${request.requestId}"
        val existing = repo.run(id)
        if (existing != null) Change(existing)
        else create(c, id, c.settings.copy(athleteCount = request.athleteCount ?: c.settings.athleteCount,
            hintsPerAthlete = request.hintsPerAthlete ?: c.settings.hintsPerAthlete))
    }

    fun schedule() {
        update { c ->
            val now = clock.instant().atZone(ZoneId.of(c.settings.zone))
            val date = now.toLocalDate().toString()
            val id = "daily-$date"
            if (!c.settings.enabled || c.scheduledDate == date || now.toLocalTime() < LocalTime.parse(c.settings.time)
                || repo.run(id) != null) Change(Unit)
            else {
                val job = create(c.copy(scheduledDate = date), id, c.settings)
                Change(Unit, job.control, job.run)
            }
        }
    }

    private fun ResearchControl.remove(id: String) =
        copy(queue = queue - id, lease = if (queue.firstOrNull() == id) null else lease)

    fun cancel(id: String) = update { c ->
        val run = get(id)
        if (id !in c.queue) Change(run)
        else {
            val cancelled = run.copy(status = RunStatus.CANCELLED)
            Change(cancelled, c.remove(id), cancelled)
        }
    }

    fun retry(id: String) = update { c ->
        val run = get(id)
        if (run.status !in setOf(RunStatus.FAILED, RunStatus.CANCELLED) || run.attempts >= 3)
            throw ResearchError(CONFLICT, "Only failed or cancelled runs with attempts left can retry")
        val queued = run.copy(status = RunStatus.QUEUED, error = null)
        Change(queued, c.enqueue(queued), queued)
    }

    fun claim(): Assignment? = update<Assignment?> { c ->
        val now = clock.millis()
        val id = c.queue.firstOrNull() ?: return@update Change(null)
        if (c.lease != null && c.lease.until > now && c.lease.deadline > now) return@update Change(null)
        val run = get(id)
        if (run.attempts >= 3) return@update Change(null, c.remove(id),
            run.copy(status = RunStatus.FAILED, error = "Lease expired after three attempts"))
        val lease = Lease(UUID.randomUUID().toString(), now + 300_000, now + 3_600_000)
        val active = run.copy(status = RunStatus.RUNNING, attempts = run.attempts + 1)
        Change(Assignment(active, lease.token), c.copy(lease = lease), active)
    }

    // All worker writes, including completion, must still own the current lease.
    private fun owned(a: Assignment, change: (ResearchRun) -> ResearchRun): Boolean = update { c ->
        val lease = c.lease
        val now = clock.millis()
        if (lease == null || lease.token != a.token || c.queue.firstOrNull() != a.run.id || now >= lease.until)
            return@update Change(false)
        val run = get(a.run.id)
        val next = if (now >= lease.deadline) run.copy(status = RunStatus.FAILED, error = "Worker timed out")
            else change(run)
        if (next.status == RunStatus.RUNNING) Change(true, c.copy(lease = lease.copy(until = now + 300_000)), next)
        else Change(false, c.remove(run.id), next)
    }

    fun heartbeat(a: Assignment) = owned(a) { it }

    fun append(a: Assignment, hint: ResearchHint) = owned(a) { run ->
        AthleteHints.append(run, hint)
    }

    fun finish(a: Assignment, error: String? = null) = owned(a) { run ->
        val failure = error ?: if (run.hints.size != run.expected) "Incomplete worker output" else null
        run.copy(status = if (failure == null) RunStatus.COMPLETED else RunStatus.FAILED, error = failure)
    }
}

class ResearchPool(val players: List<ResearchAthlete>) {
    init { require(players.distinctBy { it.id }.size == players.size && players.size >= 50) }
}
