package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.module.kotlin.jacksonObjectMapper
import java.nio.file.Path
import java.time.Clock
import java.time.Instant
import java.time.ZoneOffset
import java.util.UUID
import org.assertj.core.api.Assertions.*
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir

class ResearchAnalyticsTest {
    @TempDir lateinit var dir: Path
    private val mapper = jacksonObjectMapper()
    private val usage = mapper.readTree("""{"input_tokens":100,"output_tokens":20,"server_tool_use":{"web_search_requests":1}}""")
    private val pool = AthleteHints(listOf(ResearchSubject("p", "Player")))
    private fun engine(time: String) = ResearchJobs(LocalResearchRepository(dir, mapper),
        Clock.fixed(Instant.parse(time), ZoneOffset.UTC), listOf(pool))

    @Test
    fun `late votes update the original spend day across midnight and reopen`() {
        val first = engine("2026-12-27T04:59:00Z")
        val run = first.manual(ManualRequest(UUID.randomUUID(), 1, 2))
        val a = first.claim()!!
        val hold = first.reserve(a, SONNET_56)!!
        first.settle(hold, usage)
        assertThatThrownBy { first.settle(hold, usage) }.isInstanceOf(IllegalStateException::class.java)
        first.append(a, mapper.readTree("""{"index":0,"athleteId":"p","text":"First","category":"moment"}"""))
        val next = engine("2026-12-27T05:01:00Z")
        next.settle(next.reserve(a, SONNET_56)!!, usage)
        next.append(a, mapper.readTree("""{"index":1,"athleteId":"p","text":"Second"}"""))
        next.finish(a)
        val reviews = ResearchReviews(LocalResearchRepository(dir, mapper), ResearchProperties())
        reviews.vote(run.id, 0, "admin", Vote.UP)
        assertThat(next.analytics(2).sumOf { it.reviewed }).isZero()
        reviews.submit(run.id, "admin")
        assertThat(next.analytics(2)).containsExactly(
            ResearchMetrics("2026-12-27", 10400, 1, 0, 1, 1, 0,
                mapOf(SONNET_56 to ModelUsage(1, 100, 20, searches = 1)), mapOf("uncategorized" to CategoryMetrics(1, 1, 0))),
            ResearchMetrics("2026-12-26", 10400, 1, 0, 1, 1, 1,
                mapOf(SONNET_56 to ModelUsage(1, 100, 20, searches = 1)), mapOf("moment" to CategoryMetrics(1, 1, 1))))
        reviews.reopen(run.id, "admin")
        assertThat(next.analytics(1, java.time.LocalDate.parse("2026-12-26")).single().approved).isZero()
    }

    @Test
    fun `failed calls count reported spend but never mistake holds for charges`() {
        val jobs = engine("2026-12-27T12:00:00Z")
        jobs.manual(ManualRequest(UUID.randomUUID(), 1, 1))
        val a = jobs.claim()!!
        jobs.settle(jobs.reserve(a, SONNET_56)!!, usage)
        jobs.reserve(a, SONNET_56)
        jobs.finish(a, "Lost connection")
        assertThat(jobs.analytics(7)).containsExactly(ResearchMetrics("2026-12-27", 10400, 2, 1, 0, 0, 0,
                mapOf(SONNET_56 to ModelUsage(1, 100, 20, searches = 1)), emptyMap()))
        assertThatThrownBy { jobs.analytics(91) }.isInstanceOf(ResearchError::class.java)
    }

    @Test
    fun `production model preserves existing usage estimates`() {
        val jobs = engine("2026-12-27T12:00:00Z")
        jobs.manual(ManualRequest(UUID.randomUUID(), 1, 1))
        val owner = jobs.claim()!!
        jobs.settle(jobs.reserve(owner, SONNET_46)!!, usage)
        val day = jobs.analytics(1).single()
        assertThat(day.costMicros).isEqualTo(10_600L)
        assertThat(day.usage.keys).containsExactly(SONNET_46)
    }

    @Test
    fun `unknown models cannot spend and mixed cache lifetimes round once per request`() {
        val jobs = engine("2026-12-27T12:00:00Z")
        jobs.manual(ManualRequest(UUID.randomUUID(), 1, 1))
        val a = jobs.claim()!!
        assertThatThrownBy { jobs.reserve(a, "unknown") }.isInstanceOf(IllegalStateException::class.java)
        assertThat(jobs.analytics(1)).isEmpty()
        val cached = mapper.readTree("""{"input_tokens":1,"output_tokens":1,"cache_creation_input_tokens":3,
            "cache_creation":{"ephemeral_5m_input_tokens":1,"ephemeral_1h_input_tokens":2},
            "cache_read_input_tokens":1,"server_tool_use":{"web_search_requests":0}}""")
        repeat(2) { jobs.settle(jobs.reserve(a, SONNET_56)!!, cached) }
        val day = jobs.analytics(1).single()
        assertThat(day.costMicros).isEqualTo(46L)
        assertThat(day.usage[SONNET_56]).isEqualTo(ModelUsage(2, 2, 2, 6, 4, 2, 0))
        assertThat(mapper.readValue("""{"day":"2026-01-01"}""", ResearchDay::class.java).usage).isEmpty()
    }
}
