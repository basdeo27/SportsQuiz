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
        val access = mvc.perform(get("/v0/monitoring/admin-access").cookie(admin))
            .andExpect(status().isOk).andReturn().response
        assertThat(mapper.readTree(access.contentAsString)["researchEnabled"].booleanValue()).isTrue()
        mvc.perform(get("$path/budget")).andExpect(status().isUnauthorized)
        val budget = mvc.perform(get("$path/budget").cookie(admin)).andExpect(status().isOk).andReturn().response
        assertThat(mapper.readTree(budget.contentAsString)["limitMicros"].longValue()).isEqualTo(5_000_000L)
        val mode = mvc.perform(get("$path/mode").cookie(admin)).andExpect(status().isOk).andReturn().response
        assertThat(mapper.readTree(mode.contentAsString)["live"].asBoolean()).isFalse()
        val formats = mvc.perform(get("$path/formats").cookie(admin))
            .andExpect(status().isOk).andReturn().response
        assertThat(mapper.readTree(formats.contentAsString).map { it["topic"].asText() })
            .containsExactlyInAnyOrder("all", "nhl", "nba", "mlb", "nfl", "epl")
        mvc.perform(get("$path/settings").param("topic", "unknown").cookie(admin))
            .andExpect(status().isBadRequest)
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
                assertThat(run["candidates"]).isEqualTo(run["hints"])
                assertThat(run["subjects"]).isEqualTo(run["athletes"])
                assertThat(run["settings"]["subjectCount"].asInt()).isEqualTo(2)
                assertThat(run["hints"].size()).isEqualTo(6)
                val history = mvc.perform(get("$path/runs").cookie(admin)).andReturn().response
                val summary = mapper.readTree(history.contentAsString)[0]
                assertThat(summary["status"].asText()).isEqualTo("COMPLETED")
                assertThat(summary["candidatesGenerated"].asInt()).isEqualTo(6)
                val review = "$path/runs/manual-$uuid/candidates/0/review"
                mvc.perform(get(review).cookie(user)).andExpect(status().isForbidden)
                val voted = mvc.perform(put(review).cookie(admin).header("X-CSRF-Protection", "1")
                    .contentType("application/json").content("""{"vote":"UP"}"""))
                    .andExpect(status().isOk).andReturn().response
                assertThat(mapper.readTree(voted.contentAsString)["approved"].asBoolean()).isFalse()
                val batch = "$path/runs/manual-$uuid/review"
                mvc.perform(post("$batch/submit").cookie(user).header("X-CSRF-Protection", "1"))
                    .andExpect(status().isForbidden)
                val submitted = mvc.perform(post("$batch/submit").cookie(admin).header("X-CSRF-Protection", "1"))
                    .andExpect(status().isOk).andReturn().response
                assertThat(mapper.readTree(submitted.contentAsString)["status"].asText()).isEqualTo("REVIEWED")
                val detail = mvc.perform(get(batch).cookie(admin)).andExpect(status().isOk).andReturn().response
                assertThat(mapper.readTree(detail.contentAsString)["results"][0]["approved"].asBoolean()).isTrue()
                mvc.perform(post("$batch/reopen").cookie(admin).header("X-CSRF-Protection", "1"))
                    .andExpect(status().isOk)
                val saved = mvc.perform(get(review).cookie(admin)).andExpect(status().isOk).andReturn().response
                assertThat(mapper.readTree(saved.contentAsString)["myVote"].asText()).isEqualTo("UP")
                break
            }
            check(System.nanoTime() < deadline) { "Worker did not finish: ${run["status"]}" }
            Thread.sleep(250)
        }
    }
}
