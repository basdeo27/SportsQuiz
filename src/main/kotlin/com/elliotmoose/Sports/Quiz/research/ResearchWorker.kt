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
                        var hold: String? = null
                        process.inputStream.bufferedReader().useLines { lines ->
                            for (line in lines) {
                                val event = mapper.readTree(line)
                                when (event.path("budget").asText()) {
                                    "reserve" -> {
                                        check(live && hold == null)
                                        hold = jobs.reserve(a)
                                        if (hold == null) {
                                            jobs.finish(a, "Insufficient daily budget for another request. Retry after midnight Toronto time.")
                                            return
                                        }
                                        commands.write("approved\n")
                                        commands.flush()
                                    }
                                    "usage" -> {
                                        jobs.settle(checkNotNull(hold), event.path("usage"))
                                        hold = null
                                    }
                                    else -> {
                                        check(hold == null)
                                        if (!jobs.append(a, event)) return
                                    }
                                }
                            }
                        }
                        check(hold == null) { "Missing usage report. Reservation retained." }
                    }
                    jobs.finish(a, if (process.waitFor() == 0) null else "Worker exited unsuccessfully")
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
