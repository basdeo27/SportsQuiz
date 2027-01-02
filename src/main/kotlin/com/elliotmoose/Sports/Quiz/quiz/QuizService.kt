package com.elliotmoose.Sports.Quiz.quiz

import com.elliotmoose.Sports.Quiz.quiz.difficulty.DifficultyService
import com.elliotmoose.Sports.Quiz.quiz.model.*
import com.elliotmoose.Sports.Quiz.quiz.properties.QuizSettingsProperties
import com.elliotmoose.Sports.Quiz.quiz.repository.QuestionRepository
import com.elliotmoose.Sports.Quiz.results.ResultsService
import com.elliotmoose.Sports.Quiz.results.model.QuizResult
import org.springframework.stereotype.Service
import org.springframework.beans.factory.annotation.Value
import org.springframework.scheduling.TaskScheduler
import java.security.SecureRandom
import java.time.Clock
import java.time.Duration
import java.time.Instant
import java.util.*
import java.util.concurrent.ConcurrentHashMap
import com.elliotmoose.Sports.Quiz.common.auth.AuthenticationRequiredException

@Service
class QuizService(
    private val questionRepository: QuestionRepository,
    private val resultsService: ResultsService,
    private val difficultyService: DifficultyService,
    private val requestValidationService: QuizRequestValidationService,
    private val settings: QuizSettingsProperties,
    private val clock: Clock,
    private val scheduler: TaskScheduler,
    @Value("\${quiz.settings.session-idle-timeout:60m}")
    private val idleTimeout: Duration = Duration.ofMinutes(60)
) {
    init {
        require(idleTimeout > Duration.ZERO) { "Quiz idle timeout must be positive" }
    }

    private class Session(var quiz: Quiz, var deadline: Instant) {
        val attempts = mutableMapOf<String, Int>()
    }

    private val sessions = ConcurrentHashMap<String, Session>()
    private val secureRandom = SecureRandom()

    // Keep one pending check per session, even when gameplay repeatedly extends it.
    private fun scheduleExpiry(session: Session) {
        scheduler.schedule(Runnable {
            synchronized(session) {
                val id = session.quiz.id
                if (sessions[id] === session) {
                    if (clock.instant() >= session.deadline) sessions.remove(id, session)
                    else scheduleExpiry(session)
                }
            }
        }, session.deadline)
    }

    private fun <T> withSession(id: String, gameplay: Boolean = false, action: (Session) -> T): T {
        val session = sessions[id] ?: throw QuizNotFoundException(id)
        return synchronized(session) {
            if (sessions[id] !== session || clock.instant() >= session.deadline) {
                sessions.remove(id, session)
                throw QuizNotFoundException(id)
            }
            val result = action(session)
            if (gameplay) session.deadline = clock.instant().plus(idleTimeout)
            result
        }
    }

    fun requireOwner(quizId: String, accountId: String?) {
        withSession(quizId) { session ->
            val owner = session.quiz.accountId
            if (owner != null && owner != accountId) throw AuthenticationRequiredException()
        }
    }

    fun createQuiz(quizRequest: QuizRequest): Quiz {
        val rosterYear = if (quizRequest.type == QuizType.FACE) {
            quizRequest.year ?: questionRepository.getFaceSeasons().defaultRosterYear()
        } else null
        val availableQuestions = questionRepository.getQuestions(
            quizRequest.leagues,
            quizRequest.type,
            quizRequest.difficulty,
            quizRequest.teamIds,
            rosterYear
        )
        requestValidationService.validateCreateQuizRequest(quizRequest, availableQuestions)

        val shuffledQuestions = availableQuestions.toMutableList()
        Collections.shuffle(shuffledQuestions, secureRandom)
        val quizQuestions = shuffledQuestions.take(quizRequest.numberOfQuestions)
        val quiz = Quiz(
            type = quizRequest.type,
            difficulty = quizRequest.difficulty,
            questions = quizQuestions,
            accountId = quizRequest.accountId,
            startedAtMillis = clock.millis(),
            year = rosterYear
        )
        val session = Session(quiz, clock.instant().plus(idleTimeout))
        sessions[quiz.id] = session
        try {
            scheduleExpiry(session)
        } catch (ex: RuntimeException) {
            sessions.remove(quiz.id, session)
            throw ex
        }
        return quiz
    }

    fun getFaceTeamOptions(leagues: Set<League>, year: Int? = null): List<FaceTeamOption> {
        requestValidationService.validateFaceTeamOptionsRequest(leagues)
        return questionRepository.getFaceTeamOptions(leagues, year)
    }

    fun getFaceSeasons(): List<FaceSeasonOption> = questionRepository.getFaceSeasons().mapNotNull { season ->
        val leagues = season.leagues.filter { it !in settings.disabledFaceLeagues }
        if (leagues.isEmpty()) null else season.copy(leagues = leagues)
    }

    fun submitAnswer(answerRequest: AnswerRequest): AnswerResponse = withSession(answerRequest.quizId, gameplay = true) { session ->
        val resolvedQuiz = session.quiz
        val resolvedQuestion = requestValidationService.validateQuestionExists(
            answerRequest.questionId,
            resolvedQuiz.questions.firstOrNull { it.id == answerRequest.questionId }
        )

        val attemptsUsed = (session.attempts[resolvedQuestion.id] ?: 0) + 1

        val normalizedAnswer = normalize(answerRequest.answer)
        val difficultyResult = difficultyService.evaluateAnswer(
            difficulty = resolvedQuiz.difficulty,
            question = resolvedQuestion,
            submittedAnswer = answerRequest.answer,
            attemptsUsed = attemptsUsed
        )
        val matchedAnswer = difficultyResult.matchedAnswer
        val isCorrect = matchedAnswer != null
        val attemptsRemaining = difficultyResult.attemptsRemaining
        val shouldAdvance = difficultyResult.shouldAdvance

        val updatedQuestions = if (shouldAdvance) {
            resolvedQuiz.questions.map { questionItem ->
                if (questionItem.id == resolvedQuestion.id) {
                questionItem.copy(
                    submittedAnswer = answerRequest.answer,
                    isCorrect = isCorrect,
                    isSkipped = false,
                    hinted = answerRequest.hintUsed
                )
                } else {
                    questionItem
                }
            }
        } else {
            resolvedQuiz.questions
        }
        val updatedQuiz = markCompletedIfDone(resolvedQuiz.copy(questions = updatedQuestions))
        session.quiz = updatedQuiz
        session.attempts[resolvedQuestion.id] = attemptsUsed

        AnswerResponse(
            correct = isCorrect,
            normalizedAnswer = normalizedAnswer,
            matchedAnswer = matchedAnswer,
            correctAnswer = resolvedQuestion.fullName,
            attemptsRemaining = attemptsRemaining,
            shouldAdvance = shouldAdvance
        )
    }

    fun getQuiz(quizId: String): QuizReviewResponse {
        return withSession(quizId) { QuizReviewResponse.from(it.quiz) }
    }

    fun skipQuestion(skipRequest: SkipRequest): SkipResponse = withSession(skipRequest.quizId, gameplay = true) { session ->
        val resolvedQuiz = session.quiz
        val resolvedQuestion = requestValidationService.validateQuestionExists(
            skipRequest.questionId,
            resolvedQuiz.questions.firstOrNull { it.id == skipRequest.questionId }
        )

        val updatedQuestions = resolvedQuiz.questions.map { questionItem ->
            if (questionItem.id == resolvedQuestion.id) {
                questionItem.copy(
                    submittedAnswer = null,
                    isCorrect = false,
                    isSkipped = true,
                    hinted = skipRequest.hintUsed
                )
            } else {
                questionItem
            }
        }

        session.quiz = markCompletedIfDone(resolvedQuiz.copy(questions = updatedQuestions))
        session.attempts.remove(resolvedQuestion.id)

        SkipResponse(
            skipped = true,
            correctAnswer = resolvedQuestion.fullName
        )
    }

    private fun markCompletedIfDone(quiz: Quiz): Quiz {
        // The session lock protects completion. Publish the timestamp only after a successful save.
        if (quiz.completedAtMillis != null) return quiz
        if (!quiz.questions.all { it.isSkipped == true || it.isCorrect != null }) return quiz

        val completed = quiz.copy(completedAtMillis = clock.millis())
        resultsService.saveResult(buildResult(completed))
        return completed
    }

    private fun buildResult(quiz: Quiz): QuizResult {
        val summary = QuizScoring.summarize(quiz)
        val leagues = quiz.questions.map { it.league }.toSet()
        return QuizResult(
            quizId = quiz.id,
            userId = quiz.accountId ?: SINGLE_USER_ID,
            quizType = quiz.type,
            year = quiz.year,
            difficulty = quiz.difficulty,
            leagues = leagues,
            totalQuestions = summary.totalQuestions,
            correctCount = summary.correctCount,
            incorrectCount = summary.incorrectCount,
            skippedCount = summary.skippedCount,
            elapsedSeconds = summary.elapsedSeconds,
            score = summary.score,
            completedAtMillis = quiz.completedAtMillis ?: System.currentTimeMillis()
        )
    }

    private fun normalize(value: String): String {
        return value
            .lowercase()
            .replace(Regex("[^a-z0-9\\s]"), " ")
            .replace(Regex("\\s+"), " ")
            .trim()
    }

    fun getAvailableLeagues(): Map<QuizType, List<League>> = mapOf(
        QuizType.LOGO to League.entries.filter { it !in settings.disabledLogoLeagues },
        QuizType.FACE to League.entries.filter { it !in settings.disabledFaceLeagues }
    )

    companion object {
        private const val SINGLE_USER_ID = "single-user"
    }
}
