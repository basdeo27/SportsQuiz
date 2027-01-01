package com.elliotmoose.Sports.Quiz.quiz

import com.elliotmoose.Sports.Quiz.quiz.difficulty.DifficultyResult
import com.elliotmoose.Sports.Quiz.quiz.difficulty.DifficultyService
import com.elliotmoose.Sports.Quiz.quiz.model.*
import com.elliotmoose.Sports.Quiz.quiz.properties.QuizSettingsProperties
import com.elliotmoose.Sports.Quiz.quiz.repository.QuestionRepository
import com.elliotmoose.Sports.Quiz.results.ResultsService
import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.Test
import org.mockito.kotlin.*
import org.springframework.scheduling.TaskScheduler
import org.springframework.test.util.ReflectionTestUtils
import java.time.Clock
import java.time.Duration
import java.time.Instant
import java.util.concurrent.CompletableFuture
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class QuizSessionExpiryTest {
    private val start = Instant.parse("2026-01-01T00:00:00Z")
    @Volatile private var now = start
    private val clock = mock<Clock> {
        on { instant() } doAnswer { now }
        on { millis() } doAnswer { now.toEpochMilli() }
    }
    private val scheduler = mock<TaskScheduler>()
    private val results = mock<ResultsService>()
    private val repository = mock<QuestionRepository>()
    private val difficulty = mock<DifficultyService>()
    private val settings = QuizSettingsProperties(minQuestions = 1)
    private val service = QuizService(
        repository, results, difficulty, QuizRequestValidationService(settings), settings, clock, scheduler
    )
    private val question = Question("q", League.NBA, "logo", "Team", correctAnswers = setOf("Team"))

    private fun create(type: QuizType = QuizType.LOGO): String {
        val leagues = setOf(League.NBA)
        val year = if (type == QuizType.FACE) 2026 else null
        whenever(repository.getQuestions(leagues, type, QuizDifficulty.EASY, emptySet(), year))
            .thenReturn(listOf(question))
        return service.createQuiz(QuizRequest(leagues, 1, type = type, year = year)).id
    }

    private fun scheduledAt(time: Instant): Runnable {
        val task = argumentCaptor<Runnable>()
        verify(scheduler).schedule(task.capture(), eq(time))
        return task.firstValue
    }

    private fun sessions() = ReflectionTestUtils.getField(service, "sessions") as Map<*, *>

    @Test
    fun `answer and skip renew from successful gameplay`() {
        val id = create(QuizType.FACE)
        whenever(difficulty.evaluateAnswer(QuizDifficulty.EASY, question, "miss", 1))
            .thenReturn(DifficultyResult(null, 1, false))
        now = start.plusSeconds(3599)
        service.submitAnswer(AnswerRequest(id, "q", "miss"))
        now = start.plusSeconds(3600)
        scheduledAt(now).run()
        now = start.plusSeconds(7198)
        service.skipQuestion(SkipRequest(id, "q"))
        now = start.plusSeconds(7199)
        scheduledAt(now).run()
        assertEquals(1, service.getQuiz(id).skippedCount)
        now = start.plusSeconds(10798)
        scheduledAt(now).run()
        assertTrue(sessions().isEmpty())
    }

    @Test
    fun `scheduled cleanup removes idle state at deadline without a request`() {
        val id = create()
        now = start.plusSeconds(3600).minusMillis(1)
        service.requireOwner(id, null)
        assertEquals(id, service.getQuiz(id).quizId)
        assertThrows(QuestionNotFoundException::class.java) {
            service.skipQuestion(SkipRequest(id, "unknown"))
        }
        now = now.plusMillis(1)
        scheduledAt(now).run()
        assertTrue(sessions().isEmpty())
        verifyNoInteractions(results)
    }

    @Test
    fun `expired requests see missing quiz even before scheduler runs`() {
        val id = create()
        now = start.plus(Duration.ofHours(1))
        assertThrows(QuizNotFoundException::class.java) { service.requireOwner(id, null) }
        now = now.plusMillis(1)
        assertThrows(QuizNotFoundException::class.java) { service.getQuiz(id) }
        assertThrows(QuizNotFoundException::class.java) { service.submitAnswer(AnswerRequest(id, "q", "Team")) }
        assertThrows(QuizNotFoundException::class.java) { service.skipQuestion(SkipRequest(id, "q")) }
        verifyNoInteractions(results)
    }

    @Test
    fun `cleanup respects an in-flight save and never repeats the write`() {
        val id = create()
        val request = SkipRequest(id, "q")
        val saving = CountDownLatch(1)
        val resume = CountDownLatch(1)
        doAnswer {
            saving.countDown()
            check(resume.await(5, TimeUnit.SECONDS))
            Unit
        }.whenever(results).saveResult(any())
        now = start.plusSeconds(3599)
        val play = CompletableFuture.supplyAsync { service.skipQuestion(request) }
        assertTrue(saving.await(5, TimeUnit.SECONDS))
        now = start.plusSeconds(3600)
        val cleanup = CompletableFuture.runAsync(scheduledAt(now))
        resume.countDown()
        play.get(5, TimeUnit.SECONDS)
        cleanup.get(5, TimeUnit.SECONDS)
        service.skipQuestion(request)
        now = now.plusSeconds(3600)
        scheduledAt(now).run()
        assertTrue(sessions().isEmpty())
        verify(results).saveResult(argThat { quizId == id })
        verifyNoMoreInteractions(results)
    }
}
