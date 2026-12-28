package com.elliotmoose.Sports.Quiz.research

import com.elliotmoose.Sports.Quiz.common.auth.UserIdentityProvider
import com.elliotmoose.Sports.Quiz.monitoring.MonitoringProperties
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty
import com.fasterxml.jackson.databind.ObjectMapper
import com.fasterxml.jackson.databind.node.ObjectNode
import org.springframework.http.HttpStatus
import org.springframework.http.ResponseEntity
import org.springframework.web.bind.annotation.*

@RestController
@RequestMapping("/v0/admin/research")
@ConditionalOnProperty("quiz.research.enabled", havingValue = "true")
class ResearchController(
    private val identities: UserIdentityProvider,
    private val monitoring: MonitoringProperties,
    private val mapper: ObjectMapper,
    private val environment: org.springframework.core.env.Environment,
    private val reviews: ResearchReviews,
    private val jobs: ResearchJobs
) {
    @ModelAttribute
    fun authorize(request: jakarta.servlet.http.HttpServletRequest, @RequestHeader("Authorization", required = false) authorization: String?) {
        val user = identities.resolve(authorization)
            ?: throw ResearchError(HttpStatus.UNAUTHORIZED, "Sign in required")
        if (user.id.isBlank() || user.id !in monitoring.adminIds)
            throw ResearchError(HttpStatus.FORBIDDEN, "Admin access required")
        request.setAttribute("researchReviewer", user.id)
    }

    @GetMapping("/runs/{id}/review")
    fun batch(@PathVariable id: String, @RequestAttribute("researchReviewer") reviewer: String) =
        reviews.getBatch(id, reviewer)

    @PostMapping("/runs/{id}/review/submit")
    fun submit(@PathVariable id: String, @RequestAttribute("researchReviewer") reviewer: String) =
        reviews.submit(id, reviewer)

    @PostMapping("/runs/{id}/review/reopen")
    fun reopen(@PathVariable id: String, @RequestAttribute("researchReviewer") reviewer: String) =
        reviews.reopen(id, reviewer)

    @GetMapping("/runs/{id}/candidates/{index}/review")
    fun review(@PathVariable id: String, @PathVariable index: Int,
               @RequestAttribute("researchReviewer") reviewer: String) = reviews.get(id, index, reviewer)

    @PutMapping("/runs/{id}/candidates/{index}/review")
    fun vote(@PathVariable id: String, @PathVariable index: Int,
             @RequestAttribute("researchReviewer") reviewer: String, @RequestBody request: VoteRequest) =
        reviews.vote(id, index, reviewer, request.vote)

    @ExceptionHandler(ResearchError::class)
    fun handle(error: ResearchError) = ResponseEntity.status(error.status).body(mapOf("message" to error.message))

    // Legacy aliases belong only in HTTP responses, never in stored records.
    private fun response(value: Any, format: ResearchFormat): ObjectNode {
        val node = mapper.valueToTree<ObjectNode>(value)
        if (format == ResearchFormat()) {
            val settings = node.get("settings") as? ObjectNode ?: node
            settings.get("subjectCount")?.let { settings.set<ObjectNode>("athleteCount", it) }
            settings.get("candidatesPerSubject")?.let { settings.set<ObjectNode>("hintsPerAthlete", it) }
            for ((old, current) in mapOf("athletes" to "subjects", "hints" to "candidates",
                "hintsGenerated" to "candidatesGenerated", "hintsExpected" to "candidatesExpected",
                "athletesCompleted" to "subjectsCompleted", "athletesRequested" to "subjectsRequested")) {
                node.get(current)?.let { node.set<ObjectNode>(old, it) }
            }
        }
        return node
    }

    private fun summary(run: ResearchRun) = response(run.summary(), run.format)

    @GetMapping("/library")
    fun library() = reviews.library()

    @GetMapping("/analytics")
    fun analytics(@RequestParam(defaultValue = "30") days: Int,
                  @RequestParam(required = false) through: java.time.LocalDate?) = jobs.analytics(days, through)

    @GetMapping("/budget")
    fun budget() = jobs.budget().let {
        mapOf("day" to it.day, "limitMicros" to DAILY_LIMIT, "usedMicros" to it.usedMicros,
            "holdMicros" to REQUEST_HOLD, "unsettled" to (it.reservation != null))
    }

    @GetMapping("/mode")
    fun mode() = mapOf("live" to productionResearch(environment))

    @GetMapping("/formats")
    fun formats() = jobs.formats()

    @GetMapping("/settings")
    fun settings(@ModelAttribute format: ResearchFormat) = response(jobs.settings(format), format)

    @PutMapping("/settings")
    fun configure(@RequestBody settings: ResearchSettings, @ModelAttribute format: ResearchFormat) =
        response(jobs.configure(settings, format), format)

    @PostMapping("/runs")
    @ResponseStatus(HttpStatus.ACCEPTED)
    fun manual(@RequestBody request: ManualRequest) = summary(jobs.manual(request))

    @GetMapping("/runs")
    fun runs(@RequestAttribute("researchReviewer") reviewer: String): List<ObjectNode> {
        val statuses = reviews.statuses(reviewer)
        return jobs.history().map {
            response(it, it.format).put("reviewStatus", (statuses[it.id] ?: ReviewStatus.PENDING).name)
        }
    }

    @GetMapping("/runs/{id}")
    fun detail(@PathVariable id: String) = jobs.get(id).let { response(it, it.format) }

    @PostMapping("/runs/{id}/cancel")
    fun cancel(@PathVariable id: String) = summary(jobs.cancel(id))

    @PostMapping("/runs/{id}/stop")
    fun stop(@PathVariable id: String) = summary(jobs.stop(id))

    @PostMapping("/runs/{id}/retry")
    fun retry(@PathVariable id: String) = summary(jobs.retry(id))
}
