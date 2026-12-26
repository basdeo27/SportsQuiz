package com.elliotmoose.Sports.Quiz.account

import com.elliotmoose.Sports.Quiz.account.model.Account
import com.elliotmoose.Sports.Quiz.account.properties.AuthenticationProperties
import com.elliotmoose.Sports.Quiz.account.repository.*
import com.elliotmoose.Sports.Quiz.common.mail.LocalEmailSender
import com.fasterxml.jackson.databind.ObjectMapper
import org.assertj.core.api.Assertions.assertThat
import org.assertj.core.api.Assertions.assertThatThrownBy
import org.junit.jupiter.api.Test
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc
import org.springframework.boot.test.context.SpringBootTest
import org.springframework.security.crypto.password.PasswordEncoder
import org.springframework.test.web.servlet.MockMvc
import org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*
import org.springframework.test.web.servlet.result.MockMvcResultMatchers.status
import java.security.SecureRandom
import java.time.*
import java.util.UUID

@SpringBootTest(properties = ["quiz.storage=local", "quiz.auth.require-email-verification=true",
    "quiz.auth.allow-development-login=false", "rate-limit.auth.enabled=false", "rate-limit.read.enabled=false"])
@AutoConfigureMockMvc
class PasswordRecoveryTest {
    @Autowired lateinit var mvc: MockMvc
    @Autowired lateinit var mapper: ObjectMapper
    @Autowired lateinit var inbox: LocalEmailSender
    @Autowired lateinit var accounts: AccountRepository
    @Autowired lateinit var encoder: PasswordEncoder
    @Autowired lateinit var auth: AccountAuthentication

    private fun postJson(path: String, vararg fields: Pair<String, String>) =
        mvc.perform(post("/v0/account/$path").contentType("application/json")
            .content(mapper.writeValueAsString(fields.toMap())))

    @Test
    fun `private request response and single use reset invalidate old login and sessions`() {
        val email = "${UUID.randomUUID()}@example.test"
        val account = accounts.create(Account(username = email, email = email, nickname = "Member",
            passwordHash = encoder.encode("oldPassword"), emailVerified = true))
        val session = auth.issue(account.id)
        fun request(address: String) = postJson("forgot-password", "email" to address)
            .andExpect(status().isAccepted).andReturn().response.contentAsString
        assertThat(request(email.uppercase())).isEqualTo(request("absent@example.test"))
        val deadline = System.nanoTime() + Duration.ofSeconds(3).toNanos()
        while (inbox.latest(email) == null && System.nanoTime() < deadline) Thread.sleep(10)
        val token = requireNotNull(inbox.latest(email)).text.substringAfter("#resetPassword=").lineSequence().first()
        assertThat(token).hasSize(43)
        fun reset(password: String) = postJson("reset-password", "token" to token, "password" to password)
        reset("short").andExpect(status().isBadRequest)
        reset("é".repeat(37)).andExpect(status().isBadRequest)
        reset("newPassword").andExpect(status().isNoContent)
        reset("otherPassword").andExpect(status().isBadRequest)
        mvc.perform(get("/v0/account/me").header("Authorization", "Bearer $session")).andExpect(status().isUnauthorized)
        postJson("login", "email" to email, "password" to "oldPassword").andExpect(status().isUnauthorized)
        postJson("login", "email" to email, "password" to "newPassword").andExpect(status().isOk)
    }

    @Test
    fun `cooldown expiry and password changes protect other links even across service restarts`() {
        val email = "${UUID.randomUUID()}@example.test"
        val account = accounts.create(Account(username = email, email = email, nickname = "Player",
            passwordHash = encoder.encode("oldPassword"), emailVerified = false))
        val tokens = LocalAuthSessionRepository()
        val config = AuthenticationProperties()
        fun service(minute: Long) = PasswordRecovery(accounts, tokens, inbox, config,
            Clock.fixed(Instant.ofEpochSecond(minute * 60), ZoneOffset.UTC), SecureRandom(), encoder,
            AccountService(accounts, encoder, config))
        fun link(minute: Long): String {
            service(minute).send(email)
            return inbox.latest(email)!!.text.substringAfter("#resetPassword=").lineSequence().first()
        }
        val first = link(0)
        assertThat(link(0)).isEqualTo(first)
        val second = link(1)
        assertThatThrownBy { service(30).reset(first, "expiredPassword") }.isInstanceOf(InvalidAccountRequestException::class.java)
        val third = link(30)
        service(30).reset(second, "newPassword")
        assertThat(accounts.findById(account.id)!!.emailVerified).isTrue()
        assertThatThrownBy { service(30).reset(third, "stalePassword") }.isInstanceOf(InvalidAccountRequestException::class.java)
    }
}
