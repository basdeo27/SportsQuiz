package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.databind.JsonNode
import java.time.Clock
import java.time.LocalDate
import java.time.ZoneId
import java.util.UUID

// Integer millionths of a US dollar. One shared ledger across all formats and replicas.
const val DAILY_LIMIT = 5_000_000L
// One basic web search: short initial prompt, up to a 1M-token follow-up,
// two 3k output allowances and a $0.01 search, with a conservative margin.
const val REQUEST_HOLD = 3_250_000L

data class ResearchBudget(
    val day: String,
    val usedMicros: Long = 0,
    val reservation: String? = null,
    val ownerToken: String? = null,
    val reservedModel: String? = null
) {
    fun reserve(): ResearchBudget? {
        if (usedMicros !in 0..(DAILY_LIMIT - REQUEST_HOLD)) return null
        return copy(usedMicros = usedMicros + REQUEST_HOLD, reservation = UUID.randomUUID().toString())
    }

    fun settle(id: String, cost: Long): ResearchBudget {
        check(reservation == id && cost > 0 && usedMicros >= REQUEST_HOLD)
        return copy(usedMicros = usedMicros - REQUEST_HOLD + cost, reservation = null, reservedModel = null)
    }

    companion object {
        fun today(clock: Clock, saved: ResearchBudget?): ResearchBudget {
            val day = LocalDate.ofInstant(clock.instant(), ZoneId.of("America/Toronto")).toString()
            // A slow replica must never rewind a new day's ledger.
            check(saved == null || saved.day <= day)
            return saved?.takeIf { it.day == day } ?: ResearchBudget(day)
        }
    }
}

// The worker selects the model. Reject unknown pricing before authorizing any API call.
const val SONNET_46 = "claude-sonnet-4-6"
const val SONNET_56 = "claude-sonnet-5-6"

data class ModelUsage(
    val requests: Long = 0, val inputTokens: Long = 0, val outputTokens: Long = 0,
    val cacheWrites: Long = 0, val hourWrites: Long = 0, val cacheReads: Long = 0,
    val searches: Long = 0
) {
    operator fun plus(other: ModelUsage) = ModelUsage(
        requests + other.requests, inputTokens + other.inputTokens, outputTokens + other.outputTokens,
        cacheWrites + other.cacheWrites, hourWrites + other.hourWrites, cacheReads + other.cacheReads,
        searches + other.searches
    )

    // USD per million tokens equals microdollars per token. Round up once per request.
    fun costMicros(model: String): Long {
        // Preserve the existing conservative 4.6 ledger rates for production.
        if (model == SONNET_46) return inputTokens * 3 + outputTokens * 15 +
            cacheWrites * 6 + cacheReads + searches * 10_000
        check(model == SONNET_56) { "Unpriced research model" }
        val tenths = inputTokens * 20 + outputTokens * 100 + (cacheWrites - hourWrites) * 25 +
            hourWrites * 40 + cacheReads + searches * 100_000
        return (tenths + 9) / 10
    }

    companion object {
        fun parse(usage: JsonNode): ModelUsage {
            fun count(node: JsonNode, key: String, optional: Boolean = false): Long {
                val n = node.path(key)
                if (optional && n.isMissingNode) return 0L
                check(n.isIntegralNumber && n.canConvertToInt() && n.intValue() >= 0)
                return n.longValue()
            }
            val writes = count(usage, "cache_creation_input_tokens", true)
            val breakdown = usage.path("cache_creation")
            // If cache lifetime is unavailable, conservatively price all writes at one hour.
            val hour = if (breakdown.isObject) {
                val short = count(breakdown, "ephemeral_5m_input_tokens", true)
                val long = count(breakdown, "ephemeral_1h_input_tokens", true)
                check(short + long == writes)
                long
            } else writes
            return ModelUsage(1, count(usage, "input_tokens"), count(usage, "output_tokens"),
                writes, hour, count(usage, "cache_read_input_tokens", true),
                count(usage.path("server_tool_use"), "web_search_requests"))
        }
    }
}
