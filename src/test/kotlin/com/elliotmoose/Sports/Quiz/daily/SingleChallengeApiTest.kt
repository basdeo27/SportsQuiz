package com.elliotmoose.Sports.Quiz.daily

import com.fasterxml.jackson.databind.ObjectMapper
import jakarta.servlet.http.Cookie
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Test
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc
import org.springframework.boot.test.context.SpringBootTest
import org.springframework.test.web.servlet.MockMvc
import org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*
import org.springframework.test.web.servlet.result.MockMvcResultMatchers.status

@SpringBootTest(properties = ["quiz.storage=local", "quiz.daily.attempts.single-challenge=true",
    "quiz.daily.attempts.allow-practice-date-override=true", "rate-limit.read.enabled=false"])
@AutoConfigureMockMvc
class SingleChallengeApiTest {
    @Autowired lateinit var mvc: MockMvc
    @Autowired lateinit var mapper: ObjectMapper

    @Test
    fun oneSharedChallengeWithGuestAndAccountCompletion() {
        val path = "/v0/daily"
        fun send(url: String, body: String, vararg cookies: Cookie) =
            mvc.perform(post(url).contentType("application/json").content(body)
                .header("X-Session-Mode", "cookie").header("X-CSRF-Protection", "1")
                .also { if (cookies.isNotEmpty()) it.cookie(*cookies) })
        fun features(vararg cookies: Cookie) = mapper.readTree(mvc.perform(get("$path/features")
            .also { if (cookies.isNotEmpty()) it.cookie(*cookies) })
            .andExpect(status().isOk).andReturn().response.contentAsString)
        assertThat(features()["singleChallenge"].asBoolean()).isTrue()
        assertThat(mvc.perform(get("$path/dates")).andReturn().response.contentAsString).isEqualTo("[]")
        send(path, """{"practice":true,"date":"2026-10-25"}""").andExpect(status().isBadRequest)
        send(path, """{"date":"2000-01-01"}""").andExpect(status().isBadRequest)
        val start = send(path, "{}").andExpect(status().isOk).andReturn().response
        val guest = requireNotNull(start.getCookie("sports_quiz_daily"))
        assertThat(guest.isHttpOnly).isTrue()
        val first = mapper.readTree(start.contentAsString)
        assertThat(features(guest)["completed"].asBoolean()).isFalse()
        val id = first["sessionId"].asText()
        send("$path/give-up", """{"sessionId":"$id"}""", guest).andExpect(status().isOk)
        assertThat(features(guest)["completed"].asBoolean()).isTrue()
        assertThat(features()["completed"].asBoolean()).isFalse()
        val again = mapper.readTree(send(path, "{}", guest).andReturn().response.contentAsString)
        assertThat(again["sessionId"].asText()).isEqualTo(id)
        assertThat(again["completed"].asBoolean()).isTrue()
        val login = send("/v0/account/login", """{"email":"user","password":"user"}""")
            .andExpect(status().isOk).andReturn().response
        val user = requireNotNull(login.getCookie("sports_quiz_session"))
        val ranked = mapper.readTree(send(path, "{}", user).andExpect(status().isOk).andReturn().response.contentAsString)
        assertThat(ranked["hints"]).isEqualTo(first["hints"])
        assertThat(ranked["ranked"].asBoolean()).isTrue()
        send("$path/give-up", """{"sessionId":"${ranked["sessionId"].asText()}"}""", user).andExpect(status().isOk)
        assertThat(features(user)["completed"].asBoolean()).isTrue()
    }
}
