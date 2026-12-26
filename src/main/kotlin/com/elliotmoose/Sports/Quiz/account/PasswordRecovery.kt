package com.elliotmoose.Sports.Quiz.account

import com.elliotmoose.Sports.Quiz.account.model.Account
import com.elliotmoose.Sports.Quiz.account.properties.AuthenticationProperties
import com.elliotmoose.Sports.Quiz.account.repository.AccountRepository
import com.elliotmoose.Sports.Quiz.account.repository.AuthSession
import com.elliotmoose.Sports.Quiz.account.repository.AuthSessionRepository
import com.elliotmoose.Sports.Quiz.common.mail.EmailMessage
import com.elliotmoose.Sports.Quiz.common.mail.EmailSender
import jakarta.annotation.PreDestroy
import jakarta.validation.Valid
import org.slf4j.LoggerFactory
import org.springframework.http.HttpStatus
import org.springframework.security.crypto.password.PasswordEncoder
import org.springframework.stereotype.Service
import org.springframework.web.bind.annotation.*
import java.security.MessageDigest
import java.security.SecureRandom
import java.time.Clock
import java.time.Duration
import java.util.Base64
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

data class ResetPasswordRequest(val token: String, val password: String)

@RestController
@RequestMapping("/v0/account")
class PasswordRecoveryController(private val recovery: PasswordRecovery) {
    @PostMapping("/forgot-password")
    @ResponseStatus(HttpStatus.ACCEPTED)
    fun request(@Valid @RequestBody request: EmailRequest): Map<String, String> {
        recovery.request(request.email.trim().lowercase())
        return mapOf("message" to "If an account matches that email, a reset link will arrive shortly.")
    }

    @PostMapping("/reset-password")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    fun reset(@RequestBody request: ResetPasswordRequest) {
        recovery.reset(request.token, request.password)
    }
}

@Service
class PasswordRecovery(
    private val accounts: AccountRepository,
    private val tokens: AuthSessionRepository,
    private val sender: EmailSender,
    private val properties: AuthenticationProperties,
    private val clock: Clock,
    private val random: SecureRandom,
    private val encoder: PasswordEncoder,
    private val accountService: AccountService
) {
    private val logger = LoggerFactory.getLogger(javaClass)
    private val workers = ThreadPoolExecutor(2, 2, 0, TimeUnit.SECONDS, ArrayBlockingQueue(100))

    @PreDestroy
    fun stop() { workers.shutdown() }

    // Keep both lookup and delivery off the response path to avoid exposing membership through timing.
    fun request(email: String) {
        if (email.length > 254) return
        try {
            workers.execute {
                try { send(email) }
                catch (ex: Exception) { logger.error("Password recovery failed ({})", ex.javaClass.simpleName) }
            }
        } catch (ex: RejectedExecutionException) {
            logger.warn("Password recovery queue full")
        }
    }

    internal fun send(email: String) {
        val account = accounts.findByEmail(email) ?: return
        if (account.email != email) return
        val now = clock.millis()
        val cooldown = AuthSession("RESET_MAIL#${account.id}", account.id, "", now + 60_000, "RESET_COOLDOWN")
        if (!tokens.saveIfExpired(cooldown, now)) return
        val secret = encode(ByteArray(32).also(random::nextBytes))
        val key = "RESET#${hash(secret)}"
        val link = "${properties.frontendUrl.trimEnd('/')}#resetPassword=$secret"
        tokens.save(AuthSession(key, account.id, fingerprint(account),
            now + Duration.ofMinutes(30).toMillis(), "RESET_PASSWORD"))
        try {
            sender.send(EmailMessage(email, "Reset your Sports Quiz password",
                "Choose a new password for Sports Quiz using this link:\n\n$link\n\n" +
                    "This link expires in 30 minutes and works once. If you didn't request it, ignore this email."))
        } catch (ex: Exception) {
            tokens.delete(key)
            throw ex
        }
    }

    fun reset(token: String, password: String) {
        accountService.validatePassword(password)
        if (token.length != 43) invalid()
        val key = "RESET#${hash(token)}"
        val record = tokens.find(key) ?: invalid()
        if (record.purpose != "RESET_PASSWORD" || record.expiresAt <= clock.millis()) invalid()
        val account = accounts.findById(record.accountId) ?: invalid()
        if (account.email == null || record.credentialFingerprint != fingerprint(account)) invalid()
        // The emailed link proves mailbox ownership even if signup verification never arrived.
        val updated = account.copy(passwordHash = encoder.encode(password), emailVerified = true)
        if (record.expiresAt <= clock.millis() || tokens.consume(key) != record ||
            !accounts.replaceIfUnchanged(account, updated)) invalid()
    }

    private fun invalid(): Nothing = throw InvalidAccountRequestException("This reset link is invalid or expired. Request a new link.")
    private fun fingerprint(account: Account) = hash("${account.email}\u0000${account.passwordHash}")
    private fun encode(bytes: ByteArray) = Base64.getUrlEncoder().withoutPadding().encodeToString(bytes)
    private fun hash(value: String) = encode(MessageDigest.getInstance("SHA-256").digest(value.toByteArray()))
}
