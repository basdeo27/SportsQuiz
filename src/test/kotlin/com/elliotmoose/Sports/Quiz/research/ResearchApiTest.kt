package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.databind.ObjectMapper
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Test
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc
import org.springframework.boot.test.context.SpringBootTest
import org.springframework.test.web.servlet.MockMvc
import org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*
import org.springframework.test.web.servlet.result.MockMvcResultMatchers.status
import java.util.UUID

@SpringBootTest(properties = ["quiz.storage=local", "quiz.research.enabled=true",
    "quiz.research.directory=build/test-research/\${random.uuid}"])
@AutoConfigureMockMvc
class ResearchApiTest {
    @Autowired lateinit var mvc: MockMvc
    @Autowired lateinit var mapper: ObjectMapper

    @Test
    fun onlyAdminsCanConfigureAndEnqueue() {
        val path = "/v0/admin/research"
        fun login(email: String, password: String) = requireNotNull(mvc.perform(post("/v0/account/login")
            .header("X-Session-Mode", "cookie").contentType("application/json")
            .content("""{"email":"$email","password":"$password"}"""))
            .andExpect(status().isOk).andReturn().response.getCookie("sports_quiz_session"))
        mvc.perform(get("$path/settings")).andExpect(status().isUnauthorized)
        val user = login("user", "user")
        mvc.perform(post("$path/runs").cookie(user).header("X-CSRF-Protection", "1").contentType("application/json").content("{}"))
            .andExpect(status().isForbidden)
        val admin = login("admin@localhost.test", "admin")
        mvc.perform(put("$path/settings").cookie(admin).header("X-CSRF-Protection", "1").contentType("application/json")
            .content("""{"athleteCount":0}""")).andExpect(status().isBadRequest)
        mvc.perform(put("$path/settings").cookie(admin).header("X-CSRF-Protection", "1").contentType("application/json")
            .content("""{"athleteCount":2}""")).andExpect(status().isOk)
        val uuid = UUID.randomUUID()
        repeat(2) {
            mvc.perform(post("$path/runs").cookie(admin).header("X-CSRF-Protection", "1").contentType("application/json")
                .content("""{"requestId":"$uuid","hintsPerAthlete":3}""")).andExpect(status().isAccepted)
        }
        val recent = mvc.perform(get("$path/runs").cookie(admin)).andExpect(status().isOk).andReturn().response
        val runs = mapper.readTree(recent.contentAsString)
        assertThat(runs.size()).isEqualTo(1)
        assertThat(runs[0]["hintsExpected"].asInt()).isEqualTo(6)
        val deadline = System.nanoTime() + 15_000_000_000L
        while (true) {
            val result = mvc.perform(get("$path/runs/manual-$uuid").cookie(admin))
                .andExpect(status().isOk).andReturn().response
            val run = mapper.readTree(result.contentAsString)
            if (run["status"].asText() == "COMPLETED") {
                assertThat(run["hints"].size()).isEqualTo(6)
                break
            }
            check(System.nanoTime() < deadline) { "Worker did not finish: ${run["status"]}" }
            Thread.sleep(250)
        }
    }
}
