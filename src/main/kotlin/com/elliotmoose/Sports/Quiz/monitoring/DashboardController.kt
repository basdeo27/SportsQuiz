package com.elliotmoose.Sports.Quiz.monitoring

import com.elliotmoose.Sports.Quiz.common.auth.UserIdentityProvider
import org.springframework.http.ResponseEntity
import org.springframework.web.bind.annotation.*

internal fun hourKey(at: Long) = "HOUR#${at / 3_600_000}"
enum class VisitKind { NEW, RETURNING, REPEAT, UNKNOWN }
data class PeriodCounts(val label: String, val counts: Map<String, Long>, val traffic: ApiTraffic)
data class Dashboard(val zone: String, val periods: List<PeriodCounts>, val traffic: ApiTraffic)

@RestController
@RequestMapping("/v0/monitoring")
class DashboardController(
    private val identities: UserIdentityProvider,
    private val properties: MonitoringProperties,
    private val service: MonitoringService
) {
    @GetMapping("/admin-access")
    fun access(@RequestHeader("Authorization", required = false) authorization: String?,
               @org.springframework.beans.factory.annotation.Value("\${quiz.research.enabled:false}") research: Boolean
    ): ResponseEntity<Map<String, Boolean>> {
        val user = identities.resolve(authorization) ?: return ResponseEntity.status(401).build()
        if (user.id.isBlank() || user.id !in properties.adminIds) return ResponseEntity.status(403).build()
        return ResponseEntity.ok(mapOf("researchEnabled" to research))
    }

    @GetMapping("/dashboard")
    fun dashboard(@RequestHeader("Authorization", required = false) authorization: String?,
                  @RequestParam(defaultValue = "7d") range: String): ResponseEntity<Dashboard> {
        val user = identities.resolve(authorization) ?: return ResponseEntity.status(401).build()
        if (user.id.isBlank() || user.id !in properties.adminIds) return ResponseEntity.status(403).build()
        if (range !in setOf("24h", "7d", "30d")) return ResponseEntity.badRequest().build()
        return ResponseEntity.ok(service.dashboard(range))
    }

    @PostMapping("/visit")
    fun visit(@RequestParam kind: VisitKind): ResponseEntity<Void> {
        service.visit(kind)
        return ResponseEntity.noContent().build()
    }
}
