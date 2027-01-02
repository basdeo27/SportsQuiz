package com.elliotmoose.Sports.Quiz.monitoring

// One additive counter per occupied bin. Bound the number of keys so the entire
// flush fits one DynamoDB update expression even when both groups fill every bin.
internal val latencyBounds = buildList<Long> {
    var upper = 0L
    while (upper < Long.MAX_VALUE / 1_000_000) {
        add(upper)
        upper += when {
            upper < 20 -> 1L
            upper < 120_000 -> upper / 8
            else -> upper
        }
    }
    add(upper)
}

internal fun latencyBin(ms: Long): Long {
    val index = latencyBounds.binarySearch(ms)
    return latencyBounds[if (index >= 0) index else -index - 1]
}

data class ApiTiming(
    val requests: Long, val duration: Long, val clientErrors: Long, val serverErrors: Long,
    val p50: Long?, val p95: Long?, val p99: Long?
)

data class ApiTraffic(val consumer: ApiTiming, val research: ApiTiming, val unclassified: Long)

internal fun traffic(counts: Map<String, Long>): ApiTraffic {
    fun group(name: String): ApiTiming {
        fun read(key: String) = counts["${name}_$key"] ?: 0L
        val requests = read("requests")
        fun percentile(percent: Int): Long? {
            if (requests == 0L) return null
            var rank = (requests * percent + 99) / 100
            for (upper in latencyBounds) {
                rank -= read("ms_$upper")
                if (rank <= 0) return upper
            }
            return null
        }
        return ApiTiming(requests, read("duration"), read("clientErrors"), read("serverErrors"),
            percentile(50), percentile(95), percentile(99))
    }
    val consumer = group("consumer")
    val research = group("research")
    return ApiTraffic(consumer, research, (counts["requests"] ?: 0L) - consumer.requests - research.requests)
}
