package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.module.kotlin.jacksonObjectMapper
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import java.nio.file.Path
import java.time.Clock
import java.util.UUID

class ResearchCoverageTest {
    @TempDir lateinit var dir: Path
    private val mapper = jacksonObjectMapper()
    private val pool = AthleteHints((1..3).map { ResearchSubject(it.toString(), "Player $it") })
    private fun jobs() = ResearchJobs(LocalResearchRepository(dir, mapper), Clock.systemUTC(), listOf(pool))

    @Test
    fun partialAndEmptyPlayersSurviveRestartWithoutVoteIndexGaps() {
        val engine = jobs()
        val run = engine.manual(ManualRequest(UUID.randomUUID(), 3, 2))
        val a = engine.claim()!!
        engine.append(a, mapper.readTree("""{"index":0,"athleteId":"1","text":"A save","category":"moment","note":"Final","source":"https://example.test"}"""))
        engine.append(a, mapper.readTree("""{"index":1,"athleteId":"1","shortfall":1}"""))
        engine.append(a, mapper.readTree("""{"index":1,"athleteId":"2","shortfall":2}"""))
        engine.finish(a, "Connection interrupted")
        val next = jobs()
        val resumed = next.retry(run.id)
        assertThat(next.workerInput(resumed)).containsEntry("resumeAt", 4).containsEntry("candidateIndex", 1)
        val b = next.claim()!!
        next.append(b, mapper.readTree("""{"index":1,"athleteId":"3","text":"Number 12","category":"jersey"}"""))
        next.append(b, mapper.readTree("""{"index":2,"athleteId":"3","shortfall":1}"""))
        next.finish(b)
        val saved = jobs().get(run.id)
        assertThat(saved.status).isEqualTo(RunStatus.COMPLETED)
        assertThat(saved.candidates).hasSize(2)
        assertThat(saved.summary().subjectsCompleted).isEqualTo(3)
        assertThat(saved.shortfalls).containsEntry("2", 2)
    }

    @Test
    fun stopFreezesSavedHintsAndKeepsDraftVotes() {
        val engine = jobs()
        val reviews = ResearchReviews(LocalResearchRepository(dir, mapper), ResearchProperties())
        val run = engine.manual(ManualRequest(UUID.randomUUID(), 2, categories = standardDossier))
        val a = engine.claim()!!
        org.assertj.core.api.Assertions.assertThatThrownBy { engine.stop(run.id) }.isInstanceOf(ResearchError::class.java)
        val hint = mapper.readTree("""{"index":0,"athleteId":"1","category":"story","text":"A save","difficulty":"Hard","note":"Final"}""")
        engine.append(a, hint)
        reviews.vote(run.id, 0, "admin", Vote.UP)
        val stopped = engine.stop(run.id)
        assertThat(stopped.status).isEqualTo(RunStatus.STOPPED)
        assertThat(engine.stop(run.id)).isEqualTo(stopped)
        assertThat(engine.append(a, hint)).isFalse()
        assertThat(engine.finish(a, "Stale worker")).isFalse()
        assertThat(jobs().claim()).isNull()
        org.assertj.core.api.Assertions.assertThatThrownBy { engine.retry(run.id) }.isInstanceOf(ResearchError::class.java)
        assertThat(reviews.submit(run.id, "admin").results.single().approved).isTrue()
        assertThat(reviews.library()).hasSize(1)
    }

    @Test
    fun stoppingBudgetPausedRunKeepsOtherJobsQueued() {
        val engine = jobs()
        val run = engine.manual(ManualRequest(UUID.randomUUID(), 1, 2))
        val a = engine.claim()!!
        engine.append(a, mapper.readTree("""{"index":0,"athleteId":"1","text":"A save"}"""))
        engine.pause(a)
        val next = engine.manual(ManualRequest(UUID.randomUUID(), 1, 2))
        assertThat(engine.stop(run.id).pausedDay).isNull()
        assertThat(jobs().claim()!!.run.id).isEqualTo(next.id)
    }

    @Test
    fun allEmptyBatchCanRetryFromBeginning() {
        val engine = jobs()
        val run = engine.manual(ManualRequest(UUID.randomUUID(), 1, 2))
        val a = engine.claim()!!
        engine.append(a, mapper.readTree("""{"index":0,"athleteId":"1","shortfall":2}"""))
        engine.finish(a)
        assertThat(engine.get(run.id).error).contains("No sourced hints")
        assertThat(engine.retry(run.id).progress).isZero()
    }

    @Test
    fun standardMockDossierAndCrossLeagueApprovalLibrary() {
        val repo = LocalResearchRepository(dir, mapper)
        val reviews = ResearchReviews(repo, ResearchProperties())
        val all = AthleteHints("all", mapOf("nhl" to listOf(ResearchSubject("1", "Player 1"))), emptySet())
        val engine = ResearchJobs(repo, Clock.systemUTC(), listOf(pool, all), reviews)
        val run = engine.manual(ManualRequest(UUID.randomUUID(), 1, categories = standardDossier))
        val worker = ResearchWorker(engine, ResearchProperties(), mapper, org.springframework.mock.env.MockEnvironment())
        try { worker.execute(engine.claim()!!) } finally { worker.stop() }
        val completed = engine.get(run.id)
        assertThat(completed.status).isEqualTo(RunStatus.COMPLETED)
        assertThat(completed.candidates).hasSize(31)
        assertThat(completed.candidates.groupingBy { it["category"].asText() }.eachCount()).isEqualTo(standardDossier)
        for (i in 0..4) reviews.vote(run.id, i, "editor", Vote.UP)
        assertThat(reviews.library()).isEmpty()
        reviews.submit(run.id, "editor")
        assertThat(reviews.library()).hasSize(5)
        val topup = engine.manual(ManualRequest(UUID.randomUUID(), 1, format = all.format,
            categories = standardDossier, athleteId = "nhl:1"))
        assertThat(topup.expected).isEqualTo(26)
        assertThat(topup.plans.getValue("nhl:1")).doesNotContainKey("quote_about")
        reviews.reopen(run.id, "editor")
        assertThat(reviews.library()).isEmpty()
        assertThat(repo.control().categoryCounts).isEmpty()
    }

    @Test
    fun budgetPauseResumesInsidePlayerWithGapsAndNoAttemptPenalty() {
        val repo = LocalResearchRepository(dir, mapper)
        fun at(time: String) = ResearchJobs(repo, Clock.fixed(java.time.Instant.parse(time), java.time.ZoneOffset.UTC), listOf(pool))
        val engine = at("2026-12-27T04:59:00Z")
        val run = engine.manual(ManualRequest(UUID.randomUUID(), 1, categories = mapOf("story" to 3, "image" to 2)))
        val a = engine.claim()!!
        engine.append(a, mapper.readTree("""{"index":0,"athleteId":"1","category":"image","shortfall":2}"""))
        engine.append(a, mapper.readTree("""{"index":0,"athleteId":"1","category":"story","text":"Saved","difficulty":"Hard","note":"Private"}"""))
        engine.pause(a)
        assertThat(engine.claim()).isNull()
        assertThat(engine.get(run.id).attempts).isZero()
        val next = at("2026-12-27T05:00:00Z")
        val b = next.claim()!!
        assertThat(b.run.progress).isEqualTo(3)
        val worker = ResearchWorker(next, ResearchProperties(), mapper, org.springframework.mock.env.MockEnvironment())
        try { worker.execute(b) } finally { worker.stop() }
        val saved = next.get(run.id)
        assertThat(saved.status).isEqualTo(RunStatus.COMPLETED)
        assertThat(saved.candidates.map { it["index"].asInt() }).containsExactly(0, 1, 2)
        assertThat(saved.summary().subjectsCompleted).isEqualTo(1)
    }

    @Test
    fun validatePlanBeforeSpending() {
        for (plan in listOf(mapOf("invalid" to 1), mapOf("story" to 6), mapOf("story" to 0), standardDossier)) {
            org.assertj.core.api.Assertions.assertThatThrownBy {
                jobs().manual(ManualRequest(UUID.randomUUID(), 17, categories = plan))
            }.isInstanceOf(ResearchError::class.java)
        }
    }

    @Test
    fun scheduledDossierRetainsCustomCountsWithoutQueueingAnotherWhilePaused() {
        val repo = LocalResearchRepository(dir, mapper)
        fun day(n: Int) = ResearchJobs(repo, Clock.fixed(java.time.Instant.parse("2026-12-${n}T12:00:00Z"),
            java.time.ZoneOffset.UTC), listOf(pool))
        val first = day(26)
        val custom = mapOf("image" to 0, "story" to 2)
        first.configure(ResearchSettings(enabled = true, subjectCount = 1, candidatesPerSubject = 2, categories = custom))
        first.schedule()
        val active = first.claim()!!
        assertThat(active.run.plans["1"]).isEqualTo(mapOf("story" to 2))
        first.pause(active)
        val next = day(27)
        next.schedule()
        assertThat(next.history()).hasSize(1)
        assertThat(next.settings().categories).isEqualTo(custom)
        assertThat(next.claim()!!.run.id).isEqualTo(active.run.id)
    }
}
