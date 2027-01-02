package com.elliotmoose.Sports.Quiz.monitoring

import com.elliotmoose.Sports.Quiz.common.monitoring.CompletionType
import com.elliotmoose.Sports.Quiz.common.monitoring.UsageMonitor
import org.slf4j.LoggerFactory
import org.springframework.boot.context.properties.EnableConfigurationProperties
import org.springframework.stereotype.Service
import org.springframework.http.ResponseEntity
import org.springframework.web.bind.annotation.*
import java.security.MessageDigest
import java.time.Clock
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

@org.springframework.scheduling.annotation.EnableScheduling
@Service
@EnableConfigurationProperties(MonitoringProperties::class)
class MonitoringService(private val repository: MonitoringRepository, private val properties: MonitoringProperties, private val clock: Clock) : UsageMonitor {
    private val logger = LoggerFactory.getLogger(javaClass)
    override fun quizCompleted(id: String, type: CompletionType, completedAtMillis: Long) {
        quizResult(id, type, completedAtMillis, emptyMap())
    }
    override fun quizResult(id: String, type: CompletionType, at: Long, dimensions: Map<String, Long>) {
        try { repository.completed(id, type, date(at), at, dimensions) }
        catch (ex: Exception) { logger.error("Monitoring completion counter failed: eventId={} type={}", id, type, ex) }
    }
    override fun endpointError(method: String, route: String, status: Int) {
        try { repository.error(date(clock.millis()), method, route, status) }
        catch (ex: Exception) { logger.error("Monitoring endpoint error counter failed: route={} status={}", route, status, ex) }
    }
    private val pending = mutableMapOf<String, MutableMap<String, Long>>()

    private fun count(vararg values: Pair<String, Long>) {
        val now = clock.millis()
        synchronized(pending) {
            for (key in listOf(hourKey(now), "DAY#${date(now)}")) {
                val bucket = pending.getOrPut(key) { mutableMapOf() }
                values.forEach { (name, value) -> bucket.merge(name, value, Long::plus) }
            }
        }
    }

    override fun requestFinished(status: Int, millis: Long, research: Boolean) {
        val group = if (research) "research" else "consumer"
        val serverError = if (status >= 500) 1L else 0L
        val clientError = if (status in 400..499) 1L else 0L
        // Keep aggregate counters compatible with older dashboard clients.
        count("requests" to 1L, "duration" to millis, "serverErrors" to serverError, "clientErrors" to clientError,
            "${group}_requests" to 1L, "${group}_duration" to millis, "${group}_serverErrors" to serverError,
            "${group}_clientErrors" to clientError, "${group}_ms_${latencyBin(millis)}" to 1L)
    }

    fun visit(kind: VisitKind) = count("views" to 1L, kind.name to 1L)

    // Keep network writes off the request path. Only fixed counter names enter the buffer.
    @jakarta.annotation.PreDestroy
    @org.springframework.scheduling.annotation.Scheduled(fixedDelay = 30000)
    fun flush() {
        val snapshot = synchronized(pending) { pending.toMap().also { pending.clear() } }
        snapshot.forEach { (key, counts) ->
            try { repository.add(key, counts) }
            catch (ex: Exception) { logger.warn("Failed to persist traffic counters for {}", key, ex) }
        }
    }

    fun dashboard(range: String): Dashboard {
        val now = clock.instant().atZone(ZoneId.of(properties.zone))
        val hourly = range == "24h"
        val size = when (range) { "24h" -> 24; "7d" -> 7; "30d" -> 30; else -> error("Invalid interval") }
        val periods = (size - 1 downTo 0).map { offset ->
            if (hourly) {
                val hour = now.minusHours(offset.toLong()).withMinute(0).withSecond(0).withNano(0)
                hourKey(hour.toInstant().toEpochMilli()) to hour.toOffsetDateTime().toString()
            } else {
                val day = now.toLocalDate().minusDays(offset.toLong())
                "DAY#$day" to day.toString()
            }
        }
        val data = repository.readBuckets(periods.map { it.first })
        // Merge counts before taking ranks. Averaging hourly percentiles would skew quiet hours.
        val totals = mutableMapOf<String, Long>()
        val rows = periods.map { (key, label) ->
            val counts = data[key].orEmpty()
            counts.forEach { (name, value) -> totals.merge(name, value, Long::plus) }
            val publicCounts = counts.filterKeys {
                it != "trackingSinceMillis" && !it.startsWith("consumer_") && !it.startsWith("research_")
            }
            PeriodCounts(label, publicCounts, traffic(counts))
        }
        return Dashboard(properties.zone, rows, traffic(totals))
    }

    fun summary(requestedDate: String?): MonitoringSummary = repository.summary(requestedDate?.let { LocalDate.parse(it).toString() } ?: date(clock.millis()))
    private fun date(at: Long): String = Instant.ofEpochMilli(at).atZone(ZoneId.of(properties.zone)).toLocalDate().toString()
}

@RestController
@RequestMapping("/v0/monitoring")
class MonitoringController(private val service: MonitoringService, private val properties: MonitoringProperties) {
    @GetMapping
    fun summary(@RequestHeader("X-Monitoring-Key", required = false) key: String?,
        @RequestParam(required = false) date: String?): ResponseEntity<MonitoringSummary> {
        if (properties.apiKey.isBlank() || key == null || !MessageDigest.isEqual(properties.apiKey.toByteArray(), key.toByteArray())) {
            return ResponseEntity.notFound().build()
        }
        return try { ResponseEntity.ok(service.summary(date)) } catch (ex: java.time.format.DateTimeParseException) {
            ResponseEntity.badRequest().build()
        }
    }
}
