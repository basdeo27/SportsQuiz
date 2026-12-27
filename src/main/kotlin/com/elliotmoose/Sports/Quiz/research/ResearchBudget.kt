package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.databind.JsonNode
import java.time.Clock
import java.time.LocalDate
import java.time.ZoneId
import java.util.UUID

// Integer millionths of a US dollar. One shared ledger across all formats and replicas.
const val DAILY_LIMIT = 5_000_000L
// One basic web search: short initial prompt, up to a 1M-token follow-up,
// two 3k output allowances and a $0.01 search, rounded up at Sonnet 4.6 rates.
const val REQUEST_HOLD = 3_250_000L

data class ResearchBudget(
    val day: String,
    val usedMicros: Long = 0,
    val reservation: String? = null
) {
    fun reserve(): ResearchBudget? {
        if (usedMicros !in 0..(DAILY_LIMIT - REQUEST_HOLD)) return null
        return copy(usedMicros = usedMicros + REQUEST_HOLD, reservation = UUID.randomUUID().toString())
    }

    fun settle(id: String, cost: Long): ResearchBudget {
        check(reservation == id && cost > 0 && usedMicros >= REQUEST_HOLD)
        return copy(usedMicros = usedMicros - REQUEST_HOLD + cost, reservation = null)
    }

    companion object {
        fun today(clock: Clock, saved: ResearchBudget?): ResearchBudget {
            val day = LocalDate.ofInstant(clock.instant(), ZoneId.of("America/Toronto")).toString()
            // A slow replica must never rewind a new day's ledger.
            check(saved == null || saved.day <= day)
            return saved?.takeIf { it.day == day } ?: ResearchBudget(day)
        }

        fun cost(usage: JsonNode): Long {
            fun count(node: JsonNode, key: String, optional: Boolean = false): Long {
                val n = node.path(key)
                if (optional && n.isMissingNode) return 0L
                check(n.isIntegralNumber && n.canConvertToInt() && n.intValue() >= 0)
                return n.longValue()
            }
            // Round cached tokens up. An incomplete response leaves the full hold in place.
            val searches = count(usage.path("server_tool_use"), "web_search_requests")
            return count(usage, "input_tokens") * 3 + count(usage, "output_tokens") * 15 +
                count(usage, "cache_creation_input_tokens", true) * 6 +
                count(usage, "cache_read_input_tokens", true) + searches * 10_000
        }
    }
}
