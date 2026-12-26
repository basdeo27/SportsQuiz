package com.elliotmoose.Sports.Quiz.monitoring

import com.elliotmoose.Sports.Quiz.common.auth.UserIdentity
import com.elliotmoose.Sports.Quiz.common.auth.UserIdentityProvider
import com.elliotmoose.Sports.Quiz.common.monitoring.CompletionType
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Test
import java.time.Clock
import java.time.Instant
import java.time.ZoneOffset

class DashboardTest {
    private val clock = Clock.fixed(Instant.parse("2026-10-25T01:30:00Z"), ZoneOffset.UTC)
    private val service = MonitoringService(LocalMonitoringRepository(), MonitoringProperties(), clock)

    @Test
    fun `empty allowlist and lookalike names never grant access`() {
        val identities = object : UserIdentityProvider {
            override fun resolve(authorization: String?) = authorization?.let { UserIdentity(it, "admin") }
        }
        val closed = DashboardController(identities, MonitoringProperties(), service)
        assertThat(closed.dashboard("admin", "7d").statusCode.value()).isEqualTo(403)
        val api = DashboardController(identities, MonitoringProperties(adminIds = setOf("admin")), service)
        assertThat(api.dashboard(null, "7d").statusCode.value()).isEqualTo(401)
        assertThat(api.dashboard("player", "7d").statusCode.value()).isEqualTo(403)
        assertThat(api.dashboard("admin", "999d").statusCode.value()).isEqualTo(400)
        assertThat(api.dashboard("admin", "30d").body!!.periods).hasSize(30)
    }

    @Test
    fun `rollups handle repeated hours and deduplicate score and completion together`() {
        repeat(2) {
            service.quizResult("one", CompletionType.FACE, clock.millis() - 3600000, mapOf("points" to 50))
        }
        service.visit(VisitKind.NEW)
        service.requestFinished(503, 40)
        service.requestFinished(200, 12)
        service.flush()
        service.flush()
        val hours = service.dashboard("24h").periods
        assertThat(hours.map { it.label }).hasSize(24).doesNotHaveDuplicates()
        assertThat(hours[22].counts).containsEntry("points", 50L).containsEntry("FACE", 1L)
        assertThat(hours.last().counts).containsEntry("requests", 2L).containsEntry("serverErrors", 1L)
            .containsEntry("duration", 52L).containsEntry("NEW", 1L).doesNotContainKey("FACE")
        val days = service.dashboard("7d").periods
        assertThat(days).hasSize(7)
        assertThat(days.last().counts).containsEntry("FACE", 1L).containsEntry("views", 1L)
    }
}
