package com.elliotmoose.Sports.Quiz.research

import com.elliotmoose.Sports.Quiz.account.properties.AuthenticationProperties
import com.elliotmoose.Sports.Quiz.account.repository.AccountRepository
import com.elliotmoose.Sports.Quiz.common.mail.AccountEmails
import com.elliotmoose.Sports.Quiz.common.mail.EmailSender
import com.elliotmoose.Sports.Quiz.common.mail.LocalEmailSender
import com.elliotmoose.Sports.Quiz.monitoring.MonitoringProperties
import java.time.Clock
import java.time.Duration
import org.slf4j.LoggerFactory
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty
import org.springframework.core.env.Environment
import org.springframework.scheduling.annotation.Scheduled
import org.springframework.stereotype.Service

enum class MailKind { READY, FAILED, REMINDER }
data class ResearchMail(val runId: String, val adminId: String, val kind: MailKind, val due: Long)

@Service
@ConditionalOnProperty("quiz.research.enabled", havingValue = "true")
class ResearchNotifications(
    private val repo: ResearchRepository,
    private val accounts: AccountRepository,
    private val admins: MonitoringProperties,
    private val auth: AuthenticationProperties,
    private val config: ResearchProperties,
    private val sender: EmailSender,
    private val env: Environment,
    private val clock: Clock
) {
    private val log = LoggerFactory.getLogger(javaClass)

    // Only record work during a retriable job transaction. Never send from inside it.
    fun pending(run: ResearchRun): List<ResearchMail> {
        if (!run.id.startsWith("daily-")) return emptyList()
        val kind = when (run.status) {
            RunStatus.COMPLETED -> MailKind.READY
            RunStatus.FAILED -> if (run.failureAlertQueued) return emptyList() else MailKind.FAILED
            else -> return emptyList()
        }
        val now = clock.millis()
        return buildList {
            for (admin in admins.adminIds.filter { it.isNotBlank() }) {
                add(ResearchMail(run.id, admin, kind, now))
                if (kind == MailKind.READY && config.reminderHours > 0)
                    add(ResearchMail(run.id, admin, MailKind.REMINDER,
                        now + Duration.ofHours(config.reminderHours.toLong()).toMillis()))
            }
        }
    }

    @Scheduled(fixedDelay = 30000)
    fun dispatch() {
        if (sender !is LocalEmailSender && !productionResearch(env)) return
        for (item in repo.control().pendingMail.filter { it.due <= clock.millis() }) {
            try {
                deliver(item)
            } catch (ex: Exception) {
                log.error("Cannot prepare research notification for {} ({})", item.runId, ex.javaClass.simpleName)
            }
        }
    }

    private fun deliver(item: ResearchMail) {
        val control = repo.control()
        if (item !in control.pendingMail) return
        val run = repo.run(item.runId) ?: return
        val failed = item.kind == MailKind.FAILED
        val stale = if (failed) run.status != RunStatus.FAILED else
            repo.ballot("REVIEW#${run.id}#batch").sheets[item.adminId]?.submitted == true
        val account = if (!stale && item.adminId in admins.adminIds) accounts.findById(item.adminId) else null
        val address = account?.takeIf { it.emailVerified }?.email?.takeIf { it.isNotBlank() }
        val message = address?.let { email(run, item.kind, it) }

        // SES does not provide a send idempotency key. Claim before sending, never replay
        // an ambiguous send after a timeout or crash. Contention defers to the next poll.
        val claimed = control.copy(version = control.version + 1, pendingMail = control.pendingMail - item)
        if (!repo.commit(claimed, null)) return
        if (message == null) {
            if (!stale) log.warn("Skipped research notification for {} without a verified admin recipient", item.runId)
            return
        }
        try {
            sender.send(message)
        } catch (ex: Exception) {
            log.error("Research email delivery unconfirmed for {} ({})", item.runId, ex.javaClass.simpleName)
        }
    }

    private fun email(run: ResearchRun, kind: MailKind, to: String): com.elliotmoose.Sports.Quiz.common.mail.EmailMessage {
        val base = auth.frontendUrl.trimEnd('/') + "/admin?tab=research"
        val title = when (kind) {
            MailKind.READY -> "Your daily research is ready"
            MailKind.FAILED -> "Scheduled research failed"
            MailKind.REMINDER -> "Research is awaiting your review"
        }
        val failed = kind == MailKind.FAILED
        val hints = run.format.contentType == "athlete_hint"
        val topic = if (run.format.topic == "all") "All leagues" else run.format.topic.uppercase()
        val subjects = if (hints) "Athletes" else "Subjects"
        val candidates = if (hints) "Hints" else "Candidates"
        val summary = "$topic · $subjects: ${run.subjects.size} · $candidates: ${run.candidates.size}"
        val body = if (failed) "$summary. Check run ${run.id} in the dashboard for details and retry options."
            else "$summary. Review the batch and submit your decisions."
        val link = if (failed || !hints) "$base#${run.id}" else "$base&review=${run.id}"
        return AccountEmails.research(to, link, title, body, if (failed || !hints) "View run" else "Review hints")
    }
}
