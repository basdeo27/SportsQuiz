package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.databind.ObjectMapper
import jakarta.annotation.PreDestroy
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import org.slf4j.LoggerFactory
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty
import org.springframework.boot.context.event.ApplicationReadyEvent
import org.springframework.context.event.EventListener
import org.springframework.stereotype.Component
import org.springframework.core.env.Environment

fun productionResearch(env: Environment): Boolean =
    env.activeProfiles.toList() == listOf("prod") && env.getProperty("quiz.storage") == "dynamo"

@Component
@ConditionalOnProperty("quiz.research.enabled", havingValue = "true")
class ResearchWorker(
    private val jobs: ResearchJobs,
    private val config: ResearchProperties,
    private val mapper: ObjectMapper,
    private val env: Environment
) {
    private val logger = LoggerFactory.getLogger(javaClass)
    private val executor = Executors.newScheduledThreadPool(2)
    @Volatile private var child: Process? = null

    @EventListener(ApplicationReadyEvent::class)
    fun start() {
        executor.scheduleWithFixedDelay({
            runCatching { jobs.schedule() }.onFailure { logger.error("Research schedule check failed", it) }
        }, 0, 60, TimeUnit.SECONDS)
        executor.scheduleWithFixedDelay({
            runCatching { jobs.claim()?.let(::execute) }.onFailure { logger.error("Research queue check failed", it) }
        }, 0, 5, TimeUnit.SECONDS)
    }

    fun execute(a: Assignment) {
        try {
            if (!jobs.heartbeat(a)) return
            val live = productionResearch(env)
            val key = if (live) env.getProperty("ANTHROPIC_API_KEY") else null
            check(!live || !key.isNullOrBlank()) { "Production research requires ANTHROPIC_API_KEY" }
            val mode = if (live) "--production" else "--mock"
            val process = ProcessBuilder(config.python, "-I", "-u", config.worker, mode).apply {
                environment().keys.retainAll(setOf("PATH", "LANG", "LC_ALL", "SYSTEMROOT"))
                if (key != null) environment()["ANTHROPIC_API_KEY"] = key
                redirectError(ProcessBuilder.Redirect.INHERIT)
            }.start()
            child = process
            try {
                val watchdog = executor.scheduleWithFixedDelay({
                    if (!runCatching { jobs.heartbeat(a) }.getOrDefault(false)) process.destroyForcibly()
                }, 30, 30, TimeUnit.SECONDS)
                try {
                    process.outputStream.bufferedWriter().use { commands ->
                        commands.write(mapper.writeValueAsString(jobs.workerInput(a.run)))
                        commands.newLine()
                        commands.flush()
                        if (!live) commands.close()
                        var call = 0
                        var hold: String? = null
                        process.inputStream.bufferedReader().useLines { lines ->
                            for (line in lines) {
                                val event = mapper.readTree(line)
                                if (live && event.has("failure")) {
                                    val reason = event.path("failure").asText()
                                    check(reason.matches(Regex("HTTP [0-9]{3}|timeout|connection|invalid response|missing response field|worker")))
                                    val billing = if (hold != null) " Usage unconfirmed. Hold retained until Toronto midnight." else ""
                                    jobs.finish(a, "Research failed ($reason) at request $call.$billing")
                                    return
                                }
                                when (event.path("budget").asText()) {
                                    "reserve" -> {
                                        check(live && hold == null)
                                        call++
                                        hold = jobs.reserve(a, event.path("model").asText())
                                        if (hold == null) {
                                            logger.info("Research paused for budget run={} attempt={} call={}", a.run.id, a.run.attempts, call)
                                            jobs.pause(a)
                                            return
                                        }
                                        logger.info("Research authorized run={} attempt={} call={}", a.run.id, a.run.attempts, call)
                                        commands.write("approved\n")
                                        commands.flush()
                                    }
                                    "usage" -> {
                                        val cost = jobs.settle(checkNotNull(hold), event.path("usage"))
                                        logger.info("Research settled run={} attempt={} call={} costMicros={}",
                                            a.run.id, a.run.attempts, call, cost)
                                        hold = null
                                    }
                                    else -> {
                                        check(hold == null)
                                        if (!jobs.append(a, event)) return
                                    }
                                }
                            }
                        }
                        if (hold != null) {
                            logger.warn("Missing research usage run={} attempt={} call={}", a.run.id, a.run.attempts, call)
                            jobs.finish(a, "Provider usage missing for request $call. The budget hold remains until Toronto midnight.")
                            return
                        }
                    }
                    jobs.finish(a, if (process.waitFor() == 0) null else "Worker exited unsuccessfully. Check research request logs.")
                } finally {
                    watchdog.cancel(false)
                }
            } finally {
                process.destroyForcibly()
                child = null
            }
        } catch (ex: Exception) {
            logger.warn("Research worker failed for {}", a.run.id, ex)
            if (!executor.isShutdown) jobs.finish(a, "Worker failed. Check server logs.")
        }
    }

    @PreDestroy
    fun stop() {
        executor.shutdownNow()
        child?.destroyForcibly()
    }
}
