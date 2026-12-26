package com.elliotmoose.Sports.Quiz.quiz

import com.fasterxml.jackson.databind.ObjectMapper
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Test
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc
import org.springframework.boot.test.context.SpringBootTest
import org.springframework.http.MediaType
import org.springframework.test.web.servlet.MockMvc
import org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*
import org.springframework.test.web.servlet.result.MockMvcResultMatchers.*

@SpringBootTest(properties = ["quiz.questions.storage=local", "quiz.storage=local"])
@AutoConfigureMockMvc
class FaceSeasonApiTest {
    @Autowired private lateinit var mvc: MockMvc
    @Autowired private lateinit var mapper: ObjectMapper
    @Autowired private lateinit var results: com.elliotmoose.Sports.Quiz.results.repository.ResultRepository

    @Test
    fun `roster year works through discovery creation review and saved results`() {
        mvc.perform(get("/v0/quiz/face-seasons")).andExpect(status().isOk)
            .andExpect(jsonPath("$[0].year").value(2026))
            .andExpect(jsonPath("$[0].directory").doesNotExist())
        mvc.perform(get("/v0/quiz/teams?year=2026")).andExpect(status().isOk)
            .andExpect(jsonPath("$.length()").value(144))
        val response = mvc.perform(post("/v0/quiz").contentType(MediaType.APPLICATION_JSON)
            .content("""{"leagues":[],"teamIds":["nba-boston-celtics"],"numberOfQuestions":1,"type":"FACE","year":2026} """))
            .andExpect(status().isOk).andExpect(jsonPath("$.year").value(2026)).andReturn()
        val quiz = mapper.readTree(response.response.contentAsString)
        val id = quiz["quizId"].asText()
        mvc.perform(post("/v0/quiz/skip").contentType(MediaType.APPLICATION_JSON)
            .content(mapper.writeValueAsString(mapOf("quizId" to id, "questionId" to quiz["questions"][0]["id"].asText()))))
            .andExpect(status().isOk)
        mvc.perform(get("/v0/quiz/$id")).andExpect(status().isOk).andExpect(jsonPath("$.year").value(2026))
        assertThat(results.getResults("single-user", 100, null).single { it.quizId == id }.year).isEqualTo(2026)
    }

    @Test
    fun `MLB year selection exposes every team and creates league and team quizzes`() {
        mvc.perform(get("/v0/quiz/teams?year=2026&leagues=MLB")).andExpect(status().isOk)
            .andExpect(jsonPath("$.length()").value(30))
        mvc.perform(post("/v0/quiz").contentType(MediaType.APPLICATION_JSON)
            .content("""{"leagues":["MLB"],"difficulty":"HARD","numberOfQuestions":25,"type":"FACE","year":2026}"""))
            .andExpect(status().isOk).andExpect(jsonPath("$.year").value(2026))
            .andExpect(jsonPath("$.questions.length()").value(25))
        mvc.perform(post("/v0/quiz").contentType(MediaType.APPLICATION_JSON)
            .content("""{"leagues":[],"teamIds":["mlb-oakland-athletics"],"numberOfQuestions":1,"type":"FACE","year":2026}"""))
            .andExpect(status().isOk).andExpect(jsonPath("$.year").value(2026))
    }

    @Test
    fun `unsupported selections produce client errors and legacy requests still work`() {
        for (body in listOf(
            """{"leagues":["NBA"],"numberOfQuestions":1,"type":"FACE","year":1999}""",
            """{"leagues":["NBA"],"teamIds":["nhl-toronto-maple-leafs"],"numberOfQuestions":1,"type":"FACE","year":2026}""",
            """{"leagues":["NBA"],"numberOfQuestions":1,"type":"LOGO","year":2026}"""
        )) mvc.perform(post("/v0/quiz").contentType(MediaType.APPLICATION_JSON).content(body))
            .andExpect(status().isBadRequest)
        mvc.perform(post("/v0/quiz").contentType(MediaType.APPLICATION_JSON)
            .content("""{"leagues":["NBA"],"numberOfQuestions":1,"type":"FACE"}"""))
            .andExpect(status().isOk).andExpect(jsonPath("$.year").value(2026))
        mvc.perform(post("/v0/quiz").contentType(MediaType.APPLICATION_JSON)
            .content("""{"leagues":["NBA"],"numberOfQuestions":1,"type":"FACE","year":2025}"""))
            .andExpect(status().isOk).andExpect(jsonPath("$.year").value(2025))
        mvc.perform(post("/v0/quiz").contentType(MediaType.APPLICATION_JSON)
            .content("""{"leagues":["NBA"],"numberOfQuestions":1,"type":"LOGO"}"""))
            .andExpect(status().isOk)
    }
}
