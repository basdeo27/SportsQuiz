package com.elliotmoose.Sports.Quiz.research

import java.time.LocalDate

// Each paid worker appends consecutive candidate indices. Keep history independent
// of the rolling queue and avoid copying the candidate payload into analytics.
data class PaidSlice(val first: Int, val endExclusive: Int)
data class ResearchDay(
    val day: String,
    val costMicros: Long = 0,
    val requests: Int = 0,
    val unresolved: Int = 0,
    val slices: Map<String, List<PaidSlice>> = emptyMap(),
    val usage: Map<String, ModelUsage> = emptyMap()
) {
    fun record(runId: String, index: Int): ResearchDay {
        val ranges = slices[runId].orEmpty()
        val last = ranges.lastOrNull()
        val next = if (last != null && last.endExclusive == index)
            ranges.dropLast(1) + last.copy(endExclusive = index + 1)
        else ranges + PaidSlice(index, index + 1)
        return copy(slices = slices + (runId to next))
    }
}

data class CategoryMetrics(val generated: Int = 0, val reviewed: Int = 0, val approved: Int = 0)

data class ResearchMetrics(
    val day: String, val costMicros: Long, val requests: Int, val unresolved: Int,
    val generated: Int, val reviewed: Int, val approved: Int,
    val usage: Map<String, ModelUsage>, val categories: Map<String, CategoryMetrics>
)

class ResearchAnalytics(private val repo: ResearchRepository, private val reviews: ResearchReviews) {
    fun report(end: LocalDate, days: Int): List<ResearchMetrics> {
        validate(days in 1..90, "Choose 1–90 days")
        val kinds = mutableMapOf<String, List<String?>>()
        val ballots = mutableMapOf<String, Ballot>()
        return (0 until days).mapNotNull { offset ->
            val log = repo.researchDay(end.minusDays(offset.toLong()).toString()) ?: return@mapNotNull null
            val categories = mutableMapOf<String, CategoryMetrics>()
            var generated = 0
            var reviewed = 0
            var approved = 0
            for ((id, ranges) in log.slices) {
                val labels = kinds.getOrPut(id) {
                    repo.run(id)?.candidates.orEmpty().map { it.path("category").textValue() }
                }
                val ballot = ballots.getOrPut(id) { repo.ballot("REVIEW#$id#batch") }
                for (range in ranges) for (index in range.first until range.endExclusive) {
                    generated++
                    val result = reviews.result(ballot, index, "")
                    val submitted = result.up + result.down >= result.minimumResponses
                    val key = labels.getOrNull(index) ?: "uncategorized"
                    val counts = categories[key] ?: CategoryMetrics()
                    categories[key] = CategoryMetrics(counts.generated + 1,
                        counts.reviewed + (if (submitted) 1 else 0),
                        counts.approved + (if (result.approved) 1 else 0))
                    if (submitted) reviewed++
                    if (result.approved) approved++
                }
            }
            ResearchMetrics(log.day, log.costMicros, log.requests, log.unresolved, generated, reviewed, approved, log.usage, categories)
        }
    }
}
