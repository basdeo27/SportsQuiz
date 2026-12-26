package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.module.kotlin.jacksonObjectMapper
import org.assertj.core.api.Assertions.*
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import java.nio.file.Path
import java.time.*
import java.util.UUID
import java.util.concurrent.Executors

class ResearchJobsTest {
    @Test
    fun productionOnly() {
        val env = org.springframework.mock.env.MockEnvironment().withProperty("quiz.storage", "dynamo")
        check(!productionResearch(env))
        env.setActiveProfiles("local")
        check(!productionResearch(env))
        env.setActiveProfiles("local", "prod")
        check(!productionResearch(env))
        env.setActiveProfiles("prod")
        check(productionResearch(env))
        env.setProperty("quiz.storage", "local")
        check(!productionResearch(env))
    }

    @TempDir lateinit var dir: Path
    private val mapper = jacksonObjectMapper()
    private val pool = ResearchPool((1..60).map { ResearchAthlete(it.toString(), "Player $it") })
    private val start = Instant.parse("2026-12-26T11:00:00Z")

    private fun jobs(seconds: Long = 0) = ResearchJobs(LocalResearchRepository(dir, mapper),
        Clock.fixed(start.plusSeconds(seconds), ZoneOffset.UTC), pool)

    @Test
    fun concurrentTriggersAndClaims() {
        jobs().configure(ResearchSettings(enabled = true))
        jobs(-1).schedule()
        assertThat(jobs().history()).isEmpty()
        val request = ManualRequest(UUID.randomUUID(), 2, 3)
        Executors.newFixedThreadPool(5).use { workers ->
            val attempts = (1..10).map {
                workers.submit<Assignment?> {
                    val jobs = jobs()
                    jobs.schedule()
                    jobs.manual(request)
                    jobs.claim()
                }
            }
            assertThat(attempts.mapNotNull { it.get() }).hasSize(1)
        }
        val jobs = jobs()
        assertThat(jobs.history().map { it.hintsExpected }).containsExactlyInAnyOrder(80, 6)
        assertThat(jobs.settings().athleteCount).isEqualTo(10)
        assertThat(jobs(86400).apply { schedule() }.history()).hasSize(3)
    }

    @Test
    fun recoveryFencesStaleOwnerAndResumesInPython() {
        val first = jobs()
        val id = first.manual(ManualRequest(UUID.randomUUID())).id
        val owner = first.claim()!!
        val hint = ResearchHint(0, "1", "Persist me")
        assertThat(first.append(owner, hint)).isTrue()
        assertThat(jobs(299).claim()).isNull()
        val restarted = jobs(301)
        val replacement = restarted.claim()!!
        assertThat(first.append(owner, hint.copy(index = 1))).isFalse()
        first.finish(owner)
        val worker = ResearchWorker(restarted, ResearchProperties(), mapper, org.springframework.mock.env.MockEnvironment())
        try { worker.execute(replacement) } finally { worker.stop() }
        val result = jobs().get(id)
        assertThat(result.status).isEqualTo(RunStatus.COMPLETED)
        assertThat(result.hints.first()).isEqualTo(hint)
        assertThat(result.hints.map { it.index }).isEqualTo((0 until 80).toList())
        assertThat(result.summary().athletesCompleted).isEqualTo(10)
        assertThatThrownBy { restarted.retry(id) }.isInstanceOf(ResearchError::class.java)
    }

    @Test
    fun heartbeatExtendsLeaseButCannotExceedDeadline() {
        val id = jobs().manual(ManualRequest(UUID.randomUUID())).id
        val active = jobs().claim()!!
        for (seconds in 240L until 3600L step 240L) {
            assertThat(jobs(seconds).heartbeat(active)).isTrue()
            assertThat(jobs(seconds + 70).claim()).isNull()
        }
        assertThat(jobs(3600).heartbeat(active)).isFalse()
        assertThat(jobs().get(id).status).isEqualTo(RunStatus.FAILED)
    }

    @Test
    fun cancelRetryAndInvalidOutput() {
        val jobs = jobs()
        val id = jobs.manual(ManualRequest(UUID.randomUUID(), 1, 2)).id
        val owner = jobs.claim()!!
        assertThatThrownBy { jobs.append(owner, ResearchHint(1, "1", "Out of sequence")) }
            .isInstanceOf(IllegalStateException::class.java)
        jobs.append(owner, ResearchHint(0, "1", "OK"))
        jobs.cancel(id)
        assertThat(jobs.heartbeat(owner)).isFalse()
        assertThat(jobs.retry(id).hints).hasSize(1)
        val next = jobs.claim()!!
        jobs.finish(next)
        assertThat(jobs.get(id).status).isEqualTo(RunStatus.FAILED)
        jobs.retry(id)
        val last = jobs.claim()!!
        jobs.finish(last, "Failure")
        assertThatThrownBy { jobs.retry(id) }.isInstanceOf(ResearchError::class.java)
    }
}
