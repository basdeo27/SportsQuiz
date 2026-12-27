package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.databind.JsonNode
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
    handlers: List<ResearchHandler>,
    private val reviews: ResearchReviews = ResearchReviews(repo, ResearchProperties())
) {
    private data class Change<T>(val result: T, val control: ResearchControl? = null, val run: ResearchRun? = null)

    private fun <T> update(action: (ResearchControl) -> Change<T>): T {
        repeat(12) {
            val current = repo.control()
            val change = action(current)
            val next = change.control ?: return change.result
            // Keep history polling to one read even when candidates are large.
            val summaries = if (change.run == null) next.summaries else
                (next.summaries + (change.run.id to change.run.summary())).filterKeys { it in next.recent }
            if (repo.commit(next.copy(version = current.version + 1, summaries = summaries), change.run))
                return change.result
            Thread.sleep((5L..40L).random())
        }
        throw ResearchError(SERVICE_UNAVAILABLE, "Concurrent updates. Retry with the same request ID.")
    }

    private val registry = handlers.associateBy { it.format }

    init {
        require(registry.size == handlers.size)
        require(handlers.map { it.scheduleKey }.distinct().size == handlers.size)
        require(handlers.all { it.scheduleKey.matches(Regex("[a-z0-9_-]{1,64}")) })
    }

    private fun handler(format: ResearchFormat) = registry[format]
        ?: throw ResearchError(BAD_REQUEST, "Unsupported research format")

    fun formats() = registry.keys

    fun settings(format: ResearchFormat = ResearchFormat()) =
        repo.control().schedule(handler(format).scheduleKey).settings

    fun configure(value: ResearchSettings, format: ResearchFormat = ResearchFormat()) = update { c ->
        val h = handler(format)
        h.validateSettings(value.checked())
        Change(value, c.withSchedule(h.scheduleKey, c.schedule(h.scheduleKey).copy(settings = value)))
    }

    fun get(id: String) = repo.run(id) ?: throw ResearchError(NOT_FOUND, "Unknown research run")
    fun history(): List<RunSummary> {
        val control = repo.control()
        return control.recent.map { control.summaries[it] ?: get(it).summary() }
    }

    private fun ResearchControl.enqueue(run: ResearchRun): ResearchControl {
        if (queue.size >= 100) throw ResearchError(CONFLICT, "Research queue full")
        return copy(queue = queue + run.id, recent = (listOf(run.id) + recent).distinct().take(100))
    }

    private fun create(c: ResearchControl, id: String, h: ResearchHandler,
                       settings: ResearchSettings, date: String? = null): Change<ResearchRun>? {
        val schedule = c.schedule(h.scheduleKey)
        h.validateSettings(settings.checked())
        val indexed = reviews.indexed(c)
        val selection = h.select(settings, schedule.cursor, indexed.approvalCounts)
        if (selection.subjects.isEmpty()) return null
        check(selection.subjects.size <= settings.subjectCount)
        val run = ResearchRun(id, clock.millis(), settings, selection.subjects, format = h.format)
        val next = schedule.copy(cursor = selection.nextCursor, scheduledDate = date ?: schedule.scheduledDate)
        return Change(run, indexed.enqueue(run).withSchedule(h.scheduleKey, next), run)
    }

    fun manual(request: ManualRequest) = update { c ->
        val h = handler(request.format)
        val id = "manual-${request.requestId}"
        val existing = repo.run(id)
        if (existing != null) {
            if (existing.format != request.format) throw ResearchError(CONFLICT, "Request ID already in use")
            Change(existing)
        } else {
            val defaults = c.schedule(h.scheduleKey).settings
            create(c, id, h, defaults.copy(subjectCount = request.subjectCount ?: defaults.subjectCount,
                candidatesPerSubject = request.candidatesPerSubject ?: defaults.candidatesPerSubject))
                ?: throw ResearchError(CONFLICT, h.emptyMessage)
        }
    }

    fun schedule() {
        for (h in registry.values) update { c ->
            val schedule = c.schedule(h.scheduleKey)
            val settings = schedule.settings
            val now = clock.instant().atZone(ZoneId.of(settings.zone))
            val date = now.toLocalDate().toString()
            val id = if (h.scheduleKey == "default") "daily-$date" else "daily-${h.scheduleKey}-$date"
            if (!settings.enabled || schedule.scheduledDate == date || now.toLocalTime() < LocalTime.parse(settings.time)
                || repo.run(id) != null) Change(Unit)
            else {
                val indexed = reviews.indexed(c)
                val job = create(indexed, id, h, settings, date)
                    ?: return@update Change(Unit, indexed.takeUnless { it === c })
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
        val indexed = reviews.indexed(c)
        if (!handler(run.format).eligible(run, indexed.approvalCounts))
            throw ResearchError(CONFLICT, "This batch includes ineligible subjects. Queue a new batch instead.")
        val queued = run.copy(status = RunStatus.QUEUED, error = null)
        Change(queued, indexed.enqueue(queued), queued)
    }

    fun claim(): Assignment? = update<Assignment?> { c ->
        val now = clock.millis()
        val id = c.queue.firstOrNull() ?: return@update Change(null)
        if (c.lease != null && c.lease.until > now && c.lease.deadline > now) return@update Change(null)
        val run = get(id)
        if (run.attempts >= 3) return@update Change(null, c.remove(id),
            run.copy(status = RunStatus.FAILED, error = "Lease expired after three attempts"))
        val indexed = reviews.indexed(c)
        if (!handler(run.format).eligible(run, indexed.approvalCounts))
            return@update Change(null, indexed.remove(id), run.copy(status = RunStatus.CANCELLED,
                error = "Eligibility changed. Queue a new batch."))
        val lease = Lease(UUID.randomUUID().toString(), now + 300_000, now + 3_600_000)
        val active = run.copy(status = RunStatus.RUNNING, attempts = run.attempts + 1)
        Change(Assignment(active, lease.token), indexed.copy(lease = lease), active)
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

    fun budget() = ResearchBudget.today(clock, repo.control().budget)

    fun reserve(a: Assignment): String? = update { c ->
        val lease = c.lease
        val now = clock.millis()
        check(lease != null && a.token == lease.token && c.queue.firstOrNull() == a.run.id &&
            now < lease.until && now < lease.deadline)
        val next = ResearchBudget.today(clock, c.budget).reserve() ?: return@update Change(null)
        Change(next.reservation, c.copy(budget = next))
    }

    fun settle(id: String, usage: JsonNode) {
        val cost = ResearchBudget.cost(usage)
        update { c ->
            val budget = checkNotNull(c.budget)
            Change(Unit, c.copy(budget = budget.settle(id, cost)))
        }
        check(cost <= REQUEST_HOLD) { "Provider usage exceeded the request allowance" }
    }

    fun workerInput(run: ResearchRun) = handler(run.format).workerFields(run) + mapOf(
        "format" to run.format, "runId" to run.id, "resumeAt" to run.candidates.size
    )

    fun append(a: Assignment, candidate: JsonNode) = owned(a) { run ->
        val index = candidate.path("index")
        check(index.isInt && index.intValue() == run.candidates.size && run.candidates.size < run.expected)
        handler(run.format).validateCandidate(run, candidate)
        run.copy(candidates = run.candidates + listOf(candidate))
    }

    fun finish(a: Assignment, error: String? = null) = owned(a) { run ->
        val failure = error ?: if (!handler(run.format).complete(run)) "Incomplete worker output" else null
        run.copy(status = if (failure == null) RunStatus.COMPLETED else RunStatus.FAILED, error = failure)
    }
}
