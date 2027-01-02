package com.elliotmoose.Sports.Quiz.daily

import com.elliotmoose.Sports.Quiz.common.auth.AuthenticationRequiredException
import com.elliotmoose.Sports.Quiz.common.auth.UserIdentityProvider
import com.elliotmoose.Sports.Quiz.daily.model.*
import com.elliotmoose.Sports.Quiz.daily.properties.DailyLeaderboardProperties
import org.springframework.http.ResponseEntity
import org.springframework.http.ResponseCookie
import jakarta.servlet.http.HttpServletResponse
import com.elliotmoose.Sports.Quiz.account.properties.AuthenticationProperties
import org.springframework.web.bind.annotation.*

@RestController
@RequestMapping("/v0/daily")
class DailyController(
    private val dailyService: DailyService,
    private val scores: DailyScoreService,
    private val identities: UserIdentityProvider,
    private val auth: AuthenticationProperties,
    private val leaderboardProperties: DailyLeaderboardProperties
) {
    @GetMapping("/features")
    fun features(
        @RequestHeader("Authorization", required = false) authorization: String?,
        @CookieValue("sports_quiz_daily", required = false) guestId: String?
    ): Map<String, Any> {
        val today = scores.today()
        return mapOf("leaderboardEnabled" to leaderboardProperties.enabled,
            "singleChallenge" to dailyService.singleChallenge, "date" to today.toString(),
            "nextResetAt" to scores.nextReset(today),
            "completed" to dailyService.completed(today, identities.resolve(authorization), guestId))
    }

    @GetMapping("/dates")
    fun availableDates(): List<String> = dailyService.availableDates()

    @PostMapping
    fun start(
        @RequestBody request: DailyStartRequest,
        @CookieValue("sports_quiz_daily", required = false) guestId: String?,
        response: HttpServletResponse,
        @RequestHeader("Authorization", required = false) authorization: String?
    ): DailyStartResponse {
        val result = dailyService.start(request.date?.let(scores::parseDate) ?: scores.today(),
            identities.resolve(authorization), request.practice, guestId)
        if (dailyService.singleChallenge && !result.ranked) {
            response.addHeader("Set-Cookie", ResponseCookie.from("sports_quiz_daily", result.sessionId)
                .httpOnly(true).secure(auth.secureCookie).sameSite(auth.sameSite)
                .path("/v0/daily").maxAge(26 * 3600L).build().toString())
        }
        return result
    }

    @GetMapping("/sessions/{sessionId}")
    fun resume(@PathVariable sessionId: String, @RequestHeader("Authorization", required = false) authorization: String?): DailyStartResponse =
        dailyService.resume(sessionId, identities.resolve(authorization))

    @PostMapping("/hint")
    fun nextHint(@RequestBody request: DailyNextHintRequest,
        @RequestHeader("Authorization", required = false) authorization: String?): DailyNextHintResponse =
        dailyService.nextHint(request, identities.resolve(authorization))

    @PostMapping("/answer")
    fun submitAnswer(@RequestBody request: DailyAnswerRequest,
        @RequestHeader("Authorization", required = false) authorization: String?): DailyAnswerResponse =
        dailyService.submitAnswer(request, identities.resolve(authorization))

    @PostMapping("/give-up")
    fun giveUp(@RequestBody request: DailyGiveUpRequest,
        @RequestHeader("Authorization", required = false) authorization: String?): DailyGiveUpResponse =
        dailyService.giveUp(request, identities.resolve(authorization))

    @PostMapping("/scores")
    fun submitScore(@RequestBody request: DailyScoreSubmissionRequest,
        @RequestHeader("Authorization", required = false) authorization: String?): DailyScoreResponse =
        dailyService.submitScore(request, identities.resolve(authorization) ?: throw AuthenticationRequiredException())

    @GetMapping("/leaderboard")
    fun leaderboard(@RequestParam(required = false) date: String?, @RequestParam(required = false) limit: Int?,
        @RequestParam(required = false) cursor: String?): ResponseEntity<DailyScorePageResponse> {
        if (!leaderboardProperties.enabled) return ResponseEntity.notFound().build()
        return ResponseEntity.ok(DailyScorePageResponse.from(scores.leaderboard(date, limit, cursor)))
    }

    @GetMapping("/history")
    fun history(@RequestHeader("Authorization", required = false) authorization: String?,
        @RequestParam(required = false) limit: Int?, @RequestParam(required = false) cursor: String?): DailyScorePageResponse =
        DailyScorePageResponse.from(scores.history(identities.resolve(authorization) ?: throw AuthenticationRequiredException(), limit, cursor))

    @GetMapping("/scores/me")
    fun myScore(@RequestHeader("Authorization", required = false) authorization: String?,
        @RequestParam date: String): DailyScoreResponse? =
        scores.scoreForDay(identities.resolve(authorization) ?: throw AuthenticationRequiredException(), date)?.let(DailyScoreResponse::from)
}
