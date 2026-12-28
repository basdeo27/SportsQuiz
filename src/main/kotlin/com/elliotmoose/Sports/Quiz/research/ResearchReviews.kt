package com.elliotmoose.Sports.Quiz.research

import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty
import org.springframework.http.HttpStatus
import org.springframework.stereotype.Service

enum class Vote { UP, DOWN }
enum class ReviewStatus { PENDING, IN_PROGRESS, REVIEWED }
data class VoteRequest(val vote: Vote)
data class ReviewSheet(val choices: Map<Int, Vote> = emptyMap(), val submitted: Boolean = false) {
    fun status() = if (submitted) ReviewStatus.REVIEWED else ReviewStatus.IN_PROGRESS
    fun choice(index: Int) = choices[index] ?: if (submitted) Vote.DOWN else null
}

// votes is read only for legacy per-candidate records. New ballots hold one whole run.
data class Ballot(val version: Long = 0, val votes: Map<String, Vote> = emptyMap(),
                  val sheets: Map<String, ReviewSheet> = emptyMap())
data class ReviewResult(
    val up: Int, val down: Int, val myVote: Vote?,
    val approvalPercent: Int, val minimumResponses: Int, val approved: Boolean
)
data class BatchReview(val status: ReviewStatus, val results: List<ReviewResult>)

@Service
@ConditionalOnProperty("quiz.research.enabled", havingValue = "true")
class ResearchReviews(private val repo: ResearchRepository, private val config: ResearchProperties) {
    private fun run(id: String) = repo.run(id) ?: throw ResearchError(HttpStatus.NOT_FOUND, "Unknown run")
    private fun key(id: String) = "REVIEW#$id#batch"

    private fun ballot(id: String, control: ResearchControl): Ballot {
        val stored = repo.ballot(key(id))
        if (stored.version > 0 || id !in control.legacyReviews) return stored
        val drafts = mutableMapOf<String, MutableMap<Int, Vote>>()
        for ((record, ballot) in repo.ballots()) {
            if (!record.startsWith("REVIEW#$id#")) continue
            val index = record.substringAfterLast('#').toIntOrNull() ?: continue
            for ((user, vote) in ballot.votes) drafts.getOrPut(user) { mutableMapOf() }[index] = vote
        }
        return Ballot(sheets = drafts.mapValues { ReviewSheet(it.value) })
    }

    internal fun result(ballot: Ballot, index: Int, reviewer: String): ReviewResult {
        val total = ballot.sheets.values.count { it.submitted }
        val up = ballot.sheets.values.count { it.submitted && it.choice(index) == Vote.UP }
        return ReviewResult(up, total - up, ballot.sheets[reviewer]?.choice(index), config.approvalPercent,
            config.minimumResponses, total >= config.minimumResponses &&
                100L * up >= config.approvalPercent.toLong() * total)
    }

    private fun batch(run: ResearchRun, ballot: Ballot, reviewer: String) = BatchReview(
        ballot.sheets[reviewer]?.status() ?: ReviewStatus.PENDING,
        run.candidates.indices.map { result(ballot, it, reviewer) })

    private fun adjust(counts: MutableMap<String, Int>, categories: MutableMap<String, Map<String, Int>>, run: ResearchRun, before: Ballot, after: Ballot) {
        if (run.format.contentType != "athlete_hint") return
        for ((index, candidate) in run.candidates.withIndex()) {
            val approved = result(after, index, "").approved
            if (approved == result(before, index, "").approved) continue
            val player = athleteKey(run.format.topic, candidate.required("athleteId").asText())
            candidate.get("category")?.textValue()?.let { kind ->
                val totals = categories[player].orEmpty().toMutableMap()
                val n = (totals[kind] ?: 0) + if (approved) 1 else -1
                if (n == 0) totals.remove(kind) else totals[kind] = n
                if (totals.isEmpty()) categories.remove(player) else categories[player] = totals
            }
            val count = (counts[player] ?: 0) + if (approved) 1 else -1
            if (count == 0) counts.remove(player) else counts[player] = count
        }
    }

    fun indexed(control: ResearchControl): ResearchControl {
        val policy = "submitted-v2/${config.approvalPercent}/${config.minimumResponses}"
        if (control.approvalPolicy == policy) return control
        val counts = mutableMapOf<String, Int>()
        val categories = mutableMapOf<String, Map<String, Int>>()
        val legacy = mutableSetOf<String>()
        val converted = mutableSetOf<String>()
        val statuses = mutableMapOf<String, Map<String, ReviewStatus>>()
        if (control.version > 0) for ((record, ballot) in repo.ballots()) {
            val id = record.removePrefix("REVIEW#").substringBeforeLast('#')
            if (record == key(id)) {
                converted.add(id)
                adjust(counts, categories, run(id), Ballot(), ballot)
                statuses[id] = ballot.sheets.mapValues { it.value.status() }
            } else if (id !in converted) {
                legacy.add(id)
                statuses[id] = statuses[id].orEmpty() + ballot.votes.mapValues { ReviewStatus.IN_PROGRESS }
            }
        }
        return control.copy(approvalPolicy = policy, approvalCounts = counts, categoryCounts = categories, legacyReviews = legacy - converted,
            reviewStatuses = statuses.filterKeys { it in control.recent })
    }

    // Include older approvals even after their runs leave the recent-history window.
    fun library() = repo.ballots().flatMap { (record, ballot) ->
        if (!record.endsWith("#batch") || ballot.sheets.values.none { it.submitted }) return@flatMap emptySequence()
        val run = run(record.removePrefix("REVIEW#").removeSuffix("#batch"))
        if (run.format.contentType != "athlete_hint") return@flatMap emptySequence()
        run.candidates.asSequence().mapIndexedNotNull { index, hint ->
            if (!result(ballot, index, "").approved) return@mapIndexedNotNull null
            val id = hint.required("athleteId").asText()
            mapOf("runId" to run.id, "key" to athleteKey(run.format.topic, id),
                "name" to run.subjects.first { it.id == id }.name, "hint" to hint)
        }
    }.toList()

    fun statuses(reviewer: String): Map<String, ReviewStatus> {
        repeat(12) {
            val current = repo.control()
            val indexed = indexed(current)
            if (indexed === current || repo.commit(indexed.copy(version = current.version + 1), null))
                return indexed.reviewStatuses.mapValues { it.value[reviewer] ?: ReviewStatus.PENDING }
        }
        throw ResearchError(HttpStatus.SERVICE_UNAVAILABLE, "Please refresh review history.")
    }

    fun getBatch(id: String, reviewer: String) = batch(run(id), ballot(id, indexed(repo.control())), reviewer)

    fun get(id: String, index: Int, reviewer: String) = getBatch(id, reviewer).results.getOrNull(index)
        ?: throw ResearchError(HttpStatus.NOT_FOUND, "Unknown candidate")

    fun vote(id: String, index: Int, reviewer: String, vote: Vote): ReviewResult =
        update(id, reviewer) { run, sheet ->
            if (index !in run.candidates.indices) throw ResearchError(HttpStatus.NOT_FOUND, "Unknown candidate")
            if (sheet.submitted) throw ResearchError(HttpStatus.CONFLICT, "Reopen this review before editing.")
            sheet.copy(choices = sheet.choices + (index to vote))
        }.results[index]

    fun submit(id: String, reviewer: String) = update(id, reviewer) { run, sheet ->
        if (run.status !in setOf(RunStatus.COMPLETED, RunStatus.STOPPED) || run.candidates.isEmpty())
            throw ResearchError(HttpStatus.CONFLICT, "Finish or stop the batch before submitting your review.")
        sheet.copy(submitted = true)
    }

    fun reopen(id: String, reviewer: String) = update(id, reviewer) { _, sheet ->
        if (!sheet.submitted) throw ResearchError(HttpStatus.CONFLICT, "This review is already open.")
        sheet.copy(submitted = false)
    }

    private fun update(id: String, reviewer: String, change: (ResearchRun, ReviewSheet) -> ReviewSheet): BatchReview {
        repeat(12) {
            val control = indexed(repo.control())
            val run = run(id)
            val current = ballot(id, control)
            val old = current.sheets[reviewer] ?: ReviewSheet()
            val sheet = change(run, old)
            if (old == sheet) return batch(run, current, reviewer)
            val next = Ballot(current.version + 1, sheets = current.sheets + (reviewer to sheet))
            val categories = control.categoryCounts.toMutableMap()
            val counts = control.approvalCounts.toMutableMap()
            if (old.submitted != sheet.submitted) adjust(counts, categories, run, current, next)
            val statuses = control.reviewStatuses + (id to next.sheets.mapValues { it.value.status() })
            val revision = control.copy(version = control.version + 1, approvalCounts = counts, categoryCounts = categories,
                legacyReviews = control.legacyReviews - id, reviewStatuses = statuses.filterKeys { it in control.recent })
            if (repo.saveBallot(key(id), next, revision)) return batch(run, next, reviewer)
            Thread.sleep((5L..40L).random())
        }
        throw ResearchError(HttpStatus.SERVICE_UNAVAILABLE, "Concurrent reviews. Retry your change.")
    }
}
