package com.elliotmoose.Sports.Quiz.research

import com.elliotmoose.Sports.Quiz.common.auth.UserIdentityProvider
import com.elliotmoose.Sports.Quiz.monitoring.MonitoringProperties
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty
import org.springframework.http.HttpStatus
import org.springframework.http.ResponseEntity
import org.springframework.web.bind.annotation.*

@RestController
@RequestMapping("/v0/admin/research")
@ConditionalOnProperty("quiz.research.enabled", havingValue = "true")
class ResearchController(
    private val identities: UserIdentityProvider,
    private val monitoring: MonitoringProperties,
    private val jobs: ResearchJobs
) {
    @ModelAttribute
    fun authorize(@RequestHeader("Authorization", required = false) authorization: String?) {
        val user = identities.resolve(authorization)
            ?: throw ResearchError(HttpStatus.UNAUTHORIZED, "Sign in required")
        if (user.id.isBlank() || user.id !in monitoring.adminIds)
            throw ResearchError(HttpStatus.FORBIDDEN, "Admin access required")
    }

    @ExceptionHandler(ResearchError::class)
    fun handle(error: ResearchError) = ResponseEntity.status(error.status).body(mapOf("message" to error.message))

    @GetMapping("/settings")
    fun settings() = jobs.settings()

    @PutMapping("/settings")
    fun configure(@RequestBody settings: ResearchSettings) = jobs.configure(settings)

    @PostMapping("/runs")
    @ResponseStatus(HttpStatus.ACCEPTED)
    fun manual(@RequestBody request: ManualRequest) = jobs.manual(request).summary()

    @GetMapping("/runs")
    fun runs() = jobs.history()

    @GetMapping("/runs/{id}")
    fun detail(@PathVariable id: String) = jobs.get(id)

    @PostMapping("/runs/{id}/cancel")
    fun cancel(@PathVariable id: String) = jobs.cancel(id).summary()

    @PostMapping("/runs/{id}/retry")
    fun retry(@PathVariable id: String) = jobs.retry(id).summary()
}
