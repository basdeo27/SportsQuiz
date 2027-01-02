package com.elliotmoose.Sports.Quiz.research

import com.elliotmoose.Sports.Quiz.account.model.Account
import com.elliotmoose.Sports.Quiz.account.properties.AuthenticationProperties
import com.elliotmoose.Sports.Quiz.account.repository.LocalAccountRepository
import com.elliotmoose.Sports.Quiz.common.mail.EmailMessage
import com.elliotmoose.Sports.Quiz.common.mail.EmailSender
import com.elliotmoose.Sports.Quiz.common.mail.LocalEmailSender
import com.elliotmoose.Sports.Quiz.monitoring.MonitoringProperties
import org.springframework.mock.env.MockEnvironment
import com.fasterxml.jackson.module.kotlin.jacksonObjectMapper
import org.assertj.core.api.Assertions.*
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import java.nio.file.Path
import java.time.*
import java.util.UUID
import java.util.concurrent.Executors

class ResearchJobsTest {
    private fun hint(index: Int, id: String, text: String) =
        com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode()
            .put("index", index).put("athleteId", id).put("text", text)

    @Test
    fun productionOnly() {
        val env = org.springframework.mock.env.MockEnvironment().withProperty("quiz.storage", "dynamo")
        check(!productionResearch(env))
        env.setActiveProfiles("local")
        check(!productionResearch(env))
        env.setActiveProfiles("local", "prod")
        check(!productionResearch(env))
        env.setActiveProfiles("prod")
        check(productionResearch(env))
        env.setProperty("quiz.storage", "local")
        check(!productionResearch(env))
    }

    @TempDir lateinit var dir: Path
    private val mapper = jacksonObjectMapper()
    private val pool = AthleteHints((1..60).map { ResearchSubject(it.toString(), "Player $it") })
    private val start = Instant.parse("2026-12-26T11:00:00Z")

    private fun jobs(seconds: Long = 0) = ResearchJobs(LocalResearchRepository(dir, mapper),
        Clock.fixed(start.plusSeconds(seconds), ZoneOffset.UTC), listOf(pool))

    @Test
    fun dailyBudgetSurvivesRestartsRetriesAndTorontoMidnight() {
        val manual = jobs().manual(ManualRequest(UUID.randomUUID(), 1, 1))
        val owner = jobs().claim()!!
        val first = jobs().reserve(owner, SONNET_56)!!
        val usage = mapper.readTree("""{"input_tokens":100,"output_tokens":20,"server_tool_use":{"web_search_requests":1}}""")
        assertThatThrownBy { jobs().settle(first, mapper.readTree("{}")) }.isInstanceOf(IllegalStateException::class.java)
        assertThat(jobs().reserve(owner, SONNET_56)).isNull()
        jobs().settle(first, usage)
        assertThatThrownBy { jobs().settle(first, usage) }.isInstanceOf(IllegalStateException::class.java)
        assertThat(jobs().reserve(owner, SONNET_56)).isNotNull()
        jobs().finish(owner, "Lost connection")
        jobs().retry(manual.id)
        val retry = jobs().claim()!!
        assertThat(jobs().reserve(retry, SONNET_56)).isNull()
        assertThat(jobs(18 * 3600L - 1).budget().usedMicros).isEqualTo(REQUEST_HOLD + 10_400)
        assertThat(jobs(18 * 3600L).budget().usedMicros).isZero()
        assertThat(jobs(18 * 3600L).reserve(jobs(18 * 3600L).claim()!!, SONNET_56)).isNotNull()
    }

    @Test
    fun liveWorkerWaitsForDurablePermissionBeforeEveryCall() {
        val script = dir.resolve("paid-fixture.py")
        java.nio.file.Files.writeString(script, """
            import json, sys
            job = json.loads(sys.stdin.readline())
            print(json.dumps({"budget":"reserve","model":"$SONNET_56"}), flush=True)
            assert sys.stdin.readline().strip() == "approved"
            print(json.dumps({"budget":"usage","usage":{"input_tokens":900000,"output_tokens":20,
                  "server_tool_use":{"web_search_requests":1}}}), flush=True)
            print(json.dumps({"budget":"reserve","model":"$SONNET_56"}), flush=True)
            if sys.stdin.readline().strip() == "approved":
                raise RuntimeError("unexpected approval")
        """.trimIndent())
        val env = org.springframework.mock.env.MockEnvironment().withProperty("quiz.storage", "dynamo")
            .withProperty("ANTHROPIC_API_KEY", "fixture")
        env.setActiveProfiles("prod")
        val engine = jobs()
        val run = engine.manual(ManualRequest(UUID.randomUUID(), 2, 1))
        val worker = ResearchWorker(engine, ResearchProperties(worker = script.toString()), mapper, env)
        try { worker.execute(engine.claim()!!) } finally { worker.stop() }
        assertThat(engine.get(run.id).error).contains("daily budget")
        assertThat(jobs().budget().usedMicros).isEqualTo(1_810_200L)
    }

    @Test
    fun exactCapAndCachedUsage() {
        val usage = mapper.readTree("""{"input_tokens":100,"output_tokens":20,"cache_creation_input_tokens":100,
            "cache_read_input_tokens":200,"server_tool_use":{"web_search_requests":1}}""")
        assertThat(ModelUsage.parse(usage).costMicros(SONNET_56)).isEqualTo(10_820)
        val boundary = ResearchBudget("2026-12-26", DAILY_LIMIT - REQUEST_HOLD)
        assertThat(boundary.reserve()!!.usedMicros).isEqualTo(5_000_000)
        assertThat(boundary.copy(usedMicros = boundary.usedMicros + 1).reserve()).isNull()
    }

    @Test
    fun concurrentTriggersAndClaims() {
        jobs().configure(ResearchSettings(enabled = true))
        jobs(-1).schedule()
        assertThat(jobs().history()).isEmpty()
        val request = ManualRequest(UUID.randomUUID(), 2, 3)
        Executors.newFixedThreadPool(5).use { workers ->
            val attempts = (1..10).map {
                workers.submit<Assignment?> {
                    val jobs = jobs()
                    jobs.schedule()
                    jobs.manual(request)
                    jobs.claim()
                }
            }
            assertThat(attempts.mapNotNull { it.get() }).hasSize(1)
        }
        val jobs = jobs()
        assertThat(jobs.history().map { it.candidatesExpected }).containsExactlyInAnyOrder(80, 6)
        assertThat(jobs.settings().subjectCount).isEqualTo(10)
        assertThat(jobs(86400).apply { schedule() }.history()).hasSize(3)
    }

    @Test
    fun recoveryFencesStaleOwnerAndResumesInPython() {
        val first = jobs()
        val id = first.manual(ManualRequest(UUID.randomUUID())).id
        val owner = first.claim()!!
        val hint = hint(0, "1", "Persist me")
        assertThat(first.append(owner, hint)).isTrue()
        assertThat(jobs(299).claim()).isNull()
        val restarted = jobs(301)
        val replacement = restarted.claim()!!
        assertThat(first.append(owner, hint(1, "1", "Persist me"))).isFalse()
        first.finish(owner)
        val worker = ResearchWorker(restarted, ResearchProperties(), mapper, org.springframework.mock.env.MockEnvironment())
        try { worker.execute(replacement) } finally { worker.stop() }
        val result = jobs().get(id)
        assertThat(result.status).isEqualTo(RunStatus.COMPLETED)
        assertThat(result.candidates.first()).isEqualTo(hint)
        assertThat(result.candidates.map { it["index"].asInt() }).isEqualTo((0 until 80).toList())
        assertThat(result.summary().subjectsCompleted).isEqualTo(10)
        assertThatThrownBy { restarted.retry(id) }.isInstanceOf(ResearchError::class.java)
    }

    @Test
    fun heartbeatExtendsLeaseButCannotExceedDeadline() {
        val id = jobs().manual(ManualRequest(UUID.randomUUID())).id
        val active = jobs().claim()!!
        for (seconds in 240L until 3600L step 240L) {
            assertThat(jobs(seconds).heartbeat(active)).isTrue()
            assertThat(jobs(seconds + 70).claim()).isNull()
        }
        assertThat(jobs(3600).heartbeat(active)).isFalse()
        assertThat(jobs().get(id).status).isEqualTo(RunStatus.FAILED)
    }

    @Test
    fun cancelRetryAndInvalidOutput() {
        val jobs = jobs()
        val id = jobs.manual(ManualRequest(UUID.randomUUID(), 1, 2)).id
        val owner = jobs.claim()!!
        assertThatThrownBy { jobs.append(owner, hint(1, "1", "Out of sequence")) }
            .isInstanceOf(IllegalStateException::class.java)
        jobs.append(owner, hint(0, "1", "OK"))
        jobs.cancel(id)
        assertThat(jobs.heartbeat(owner)).isFalse()
        assertThat(jobs.retry(id).candidates).hasSize(1)
        val next = jobs.claim()!!
        jobs.finish(next)
        assertThat(jobs.get(id).status).isEqualTo(RunStatus.FAILED)
        jobs.retry(id)
        val last = jobs.claim()!!
        jobs.finish(last, "Failure")
        assertThatThrownBy { jobs.retry(id) }.isInstanceOf(ResearchError::class.java)
    }

    @Test
    fun legacyRecord() {
        val run = mapper.readValue("""{"id":"old","createdAt":1,
            "settings":{"athleteCount":1,"hintsPerAthlete":2},
            "athletes":[{"id":"1","name":"Player"}],
            "hints":[{"index":0,"athleteId":"1","text":"Saved"}]}""", ResearchRun::class.java)
        assertThat(run.format).isEqualTo(pool.format)
        assertThat(run.expected).isEqualTo(2)
        assertThat(run.candidates.single()).isEqualTo(hint(0, "1", "Saved"))
        assertThat(run.subjects.single().name).isEqualTo("Player")
    }

    @Test
    fun independentSchedulesAndNonAthleteWorker() {
        val fixture = object : ResearchHandler {
            override val format = ResearchFormat("question", "history", 1)
            override val scheduleKey = "history"
            override fun select(settings: ResearchSettings, cursor: Int, approvals: Map<String, Int>) =
                Selection(listOf(ResearchSubject("era", "Ancient history")), cursor + 1)
            override fun workerFields(run: ResearchRun) = mapOf("topic" to run.subjects.single().name)
            override fun validateCandidate(run: ResearchRun, candidate: com.fasterxml.jackson.databind.JsonNode) {
                check(candidate.path("question").isTextual && candidate.path("answer").isTextual)
            }
        }
        val engine = ResearchJobs(LocalResearchRepository(dir, mapper), Clock.fixed(start, ZoneOffset.UTC),
            listOf(fixture, pool))
        engine.configure(ResearchSettings(enabled = true))
        engine.configure(ResearchSettings(enabled = true, subjectCount = 1, candidatesPerSubject = 1), fixture.format)
        repeat(2) { engine.schedule() }
        assertThat(engine.history().map { it.candidatesExpected }).containsExactlyInAnyOrder(1, 80)
        val active = engine.claim()!!
        assertThat(active.run.format).isEqualTo(fixture.format)
        assertThatThrownBy { engine.append(active, hint(0, "1", "Wrong type")) }
            .isInstanceOf(IllegalStateException::class.java)
        val script = dir.resolve("fixture.py")
        java.nio.file.Files.writeString(script, """
            import sys, json
            job = json.load(sys.stdin)
            assert job["topic"] == "Ancient history" and "athletes" not in job
            print(json.dumps(dict(index=job["resumeAt"], question="Who?", answer="Example")))
        """.trimIndent())
        val worker = ResearchWorker(engine, ResearchProperties(worker = script.toString()), mapper,
            org.springframework.mock.env.MockEnvironment())
        try { worker.execute(active) } finally { worker.stop() }
        val saved = engine.get(active.run.id)
        assertThat(saved.status).isEqualTo(RunStatus.COMPLETED)
        assertThat(saved.candidates.single().path("answer").asText()).isEqualTo("Example")
        assertThat(engine.claim()!!.run.subjects.first().id).isEqualTo("1")
        assertThatThrownBy { engine.manual(ManualRequest(UUID.randomUUID(), format = fixture.format.copy(schemaVersion = 2))) }
            .isInstanceOf(ResearchError::class.java)
    }

    @Test
    fun votesArePerRespondentAndSurviveWorkerWrites() {
        val jobs = jobs()
        val id = jobs.manual(ManualRequest(UUID.randomUUID(), 1, 2)).id
        val owner = jobs.claim()!!
        jobs.append(owner, hint(0, "1", "First"))
        fun reviews(percent: Int = 60, minimum: Int = 1) = ResearchReviews(LocalResearchRepository(dir, mapper),
            ResearchProperties(approvalPercent = percent, minimumResponses = minimum))
        assertThat(reviews().get(id, 0, "a").approved).isFalse()
        assertThatThrownBy { reviews().vote(id, 1, "a", Vote.UP) }.isInstanceOf(ResearchError::class.java)
        val first = reviews().vote(id, 0, "a", Vote.UP)
        assertThat(first.approved).isFalse()
        assertThat(reviews().get(id, 0, "b").myVote).isNull()
        assertThatThrownBy { reviews().submit(id, "a") }.isInstanceOf(ResearchError::class.java)
        jobs.append(owner, hint(1, "1", "Second"))
        jobs.finish(owner)
        assertThat(reviews().vote(id, 0, "a", Vote.UP)).isEqualTo(first)
        assertThat(reviews().statuses("a")[id]).isEqualTo(ReviewStatus.IN_PROGRESS)
        val submitted = reviews().submit(id, "a")
        assertThat(submitted.results.first().approved).isTrue()
        assertThat(submitted.results.last().myVote).isEqualTo(Vote.DOWN)
        assertThat(reviews().submit(id, "a")).isEqualTo(submitted)
        assertThat(reviews().statuses("a")[id]).isEqualTo(ReviewStatus.REVIEWED)
        assertThat(reviews().statuses("b")[id]).isEqualTo(ReviewStatus.PENDING)
        assertThatThrownBy { reviews().vote(id, 0, "a", Vote.DOWN) }.isInstanceOf(ResearchError::class.java)
        assertThat(reviews(minimum = 2).get(id, 0, "b").approved).isFalse()
        assertThat(reviews().vote(id, 0, "b", Vote.DOWN).approved).isTrue()
        assertThat(reviews().submit(id, "b").results.first().approved).isFalse()
        assertThat(reviews(50).get(id, 0, "a").approved).isTrue()
        Executors.newFixedThreadPool(3).use { workers ->
            listOf("c", "d", "e").map { user ->
                workers.submit {
                    reviews().vote(id, 0, user, if (user == "e") Vote.DOWN else Vote.UP)
                    reviews().submit(id, user)
                }
            }.forEach { it.get() }
        }
        assertThat(reviews().get(id, 0, "a")).isEqualTo(ReviewResult(3, 2, Vote.UP, 60, 1, true))
        assertThat(reviews(61).get(id, 0, "a").approved).isFalse()
        assertThat(reviews().reopen(id, "a").results.first().up).isEqualTo(2)
        assertThat(reviews().get(id, 1, "a").myVote).isNull()
        reviews().vote(id, 0, "a", Vote.DOWN)
        assertThat(reviews().submit(id, "a").results.first()).isEqualTo(ReviewResult(2, 3, Vote.DOWN, 60, 1, false))
        assertThat(reviews().get(id, 1, "a").myVote).isEqualTo(Vote.DOWN)
    }

    @Test
    fun mixedBatchesRotateAcrossLeagueRostersAndResume() {
        val rosters = AthleteRosters(mapper)
        val mixed = rosters.mixed()
        val leagues = listOf("nhl", "nba", "mlb", "nfl", "epl")
        val first = mixed.select(ResearchSettings(subjectCount = 3), 0)
        val second = mixed.select(ResearchSettings(subjectCount = 7), first.nextCursor)
        val combined = first.subjects + second.subjects
        assertThat(combined.map { it.id.substringBefore(":") }).isEqualTo(leagues + leagues)
        leagues.forEachIndexed { index, league ->
            val handler = rosters.single(league)
            val stars = javaClass.getResourceAsStream("/data/faces/2026/$league.json")!!.use { input ->
                mapper.readTree(input).filter { it["isAllStar"].asBoolean() }.map { it["id"].asText() }
            }
            val selected = handler.select(ResearchSettings(subjectCount = 50), 0).subjects.map { it.id }
            assertThat(selected).isEqualTo(stars.take(50))
            val players = handler.select(ResearchSettings(subjectCount = 2), 0).subjects
            players.forEachIndexed { round, player ->
                assertThat(combined[index + round * leagues.size]).isEqualTo(player.copy(id = "$league:${player.id}"))
            }
        }
        val engine = ResearchJobs(LocalResearchRepository(dir, mapper), Clock.fixed(start, ZoneOffset.UTC),
            listOf(pool, mixed))
        val run = engine.manual(ManualRequest(UUID.randomUUID(), 10, 1, mixed.format))
        val worker = ResearchWorker(engine, ResearchProperties(), mapper, org.springframework.mock.env.MockEnvironment())
        try { worker.execute(engine.claim()!!) } finally { worker.stop() }
        val result = engine.get(run.id)
        assertThat(result.status).isEqualTo(RunStatus.COMPLETED)
        assertThat(result.candidates.map { it["athleteId"].asText() }).isEqualTo(combined.map { it.id })
    }

    @Test
    fun allStarsHaveGlobalPriorityUntilFiveApprovedHintsEach() {
        val repo = LocalResearchRepository(dir, mapper)
        val players = listOf(ResearchSubject("1", "Regular"), ResearchSubject("2", "Star"))
        val stars = setOf("nhl:2", "nba:2")
        val leagues = mapOf("nhl" to players, "nba" to players)
        val nhl = AthleteHints("nhl", mapOf("nhl" to players), stars)
        val mixed = AthleteHints("all", leagues, stars)
        val engine = ResearchJobs(repo, Clock.fixed(start, ZoneOffset.UTC), listOf(nhl, mixed))
        val reviews = ResearchReviews(repo, ResearchProperties())
        fun batch(h: AthleteHints) = engine.manual(ManualRequest(UUID.randomUUID(), 10, 5, h.format))
        fun generate(h: AthleteHints, player: String): String {
            val run = batch(h)
            assertThat(run.subjects.map { it.id }).containsExactly(player)
            val owner = engine.claim()!!
            repeat(5) { engine.append(owner, hint(it, player, "Hint $it")) }
            engine.finish(owner)
            return run.id
        }
        val first = generate(nhl, "2")
        repeat(4) { reviews.vote(first, it, "admin", Vote.UP) }
        assertThat(mixed.select(ResearchSettings(), 0, repo.control().approvalCounts).subjects).hasSize(2)
        reviews.vote(first, 4, "admin", Vote.UP)
        assertThat(repo.control().approvalCounts).isEmpty()
        reviews.submit(first, "admin")
        val old = repo.control()
        check(repo.commit(old.copy(version = old.version + 1, approvalPolicy = null, approvalCounts = emptyMap()), null))
        assertThat(reviews.indexed(repo.control()).approvalCounts).isEqualTo(mapOf("nhl:2" to 5))
        assertThatThrownBy { batch(nhl) }.isInstanceOf(ResearchError::class.java)
        engine.configure(ResearchSettings(enabled = true))
        engine.schedule()
        assertThat(engine.claim()).isNull()
        val second = generate(mixed, "nba:2")
        repeat(5) { reviews.vote(second, it, "admin", Vote.UP) }
        reviews.submit(second, "admin")
        engine.schedule()
        val regular = engine.claim()!!
        assertThat(regular.run.subjects.map { it.id }).containsExactly("1")
        engine.cancel(regular.run.id)
        reviews.reopen(first, "admin")
        reviews.vote(first, 0, "admin", Vote.DOWN)
        reviews.submit(first, "admin")
        assertThatThrownBy { engine.retry(regular.run.id) }.isInstanceOf(ResearchError::class.java)
        assertThat(batch(mixed).subjects.map { it.id }).containsExactly("nhl:2")
    }

    @Test
    fun legacyVotesBecomeDraftsAndStayIndependentAfterMigration() {
        val engine = jobs()
        val id = engine.manual(ManualRequest(UUID.randomUUID(), 1, 2)).id
        val owner = engine.claim()!!
        repeat(2) { engine.append(owner, hint(it, "1", "Hint $it")) }
        engine.finish(owner)
        val repo = LocalResearchRepository(dir, mapper)
        val old = repo.control()
        check(repo.saveBallot("REVIEW#$id#0", Ballot(1, mapOf("a" to Vote.UP, "b" to Vote.DOWN)),
            old.copy(version = old.version + 1, approvalPolicy = "60/1", approvalCounts = mapOf("nhl:1" to 1))))
        val reviews = ResearchReviews(repo, ResearchProperties())
        assertThat(reviews.statuses("b")[id]).isEqualTo(ReviewStatus.IN_PROGRESS)
        assertThat(repo.control().approvalCounts).isEmpty()
        assertThat(reviews.get(id, 0, "a")).isEqualTo(ReviewResult(0, 0, Vote.UP, 60, 1, false))
        reviews.submit(id, "a")
        assertThat(reviews.get(id, 0, "b")).isEqualTo(ReviewResult(1, 0, Vote.DOWN, 60, 1, true))
        assertThat(reviews.submit(id, "b").results.first().approved).isFalse()
        assertThat(repo.control().approvalCounts).isEmpty()
        reviews.reopen(id, "b")
        assertThat(repo.control().approvalCounts).isEqualTo(mapOf("nhl:1" to 1))
    }
    @Test
    fun scheduledMailIsPerAdminAndDeduplicatedAcrossReplicas() {
        val repo = LocalResearchRepository(dir, mapper)
        val accounts = LocalAccountRepository()
        val admins = MonitoringProperties(adminIds = setOf("a", "b", "missing", "unverified"))
        for (id in admins.adminIds - "missing")
            accounts.save(Account(id, id, "hash", id, email = "$id@example.org", emailVerified = id != "unverified"))
        val messages = java.util.concurrent.CopyOnWriteArrayList<EmailMessage>()
        val fake = object : EmailSender {
            override fun send(message: EmailMessage) { messages.add(message) }
        }
        val prod = MockEnvironment().withProperty("quiz.storage", "dynamo").apply { setActiveProfiles("prod") }
        val config = ResearchProperties(reminderHours = 24)
        fun mail(hours: Long = 0, sender: EmailSender = fake, env: MockEnvironment = prod) =
            ResearchNotifications(repo, accounts, admins, AuthenticationProperties(), config, sender, env,
                Clock.fixed(start.plusSeconds(hours * 3600), ZoneOffset.UTC))
        val jobs = ResearchJobs(repo, Clock.fixed(start, ZoneOffset.UTC), listOf(pool), notifications = mail())
        jobs.configure(ResearchSettings(enabled = true, subjectCount = 1, candidatesPerSubject = 1))
        jobs.schedule()
        val owner = jobs.claim()!!
        jobs.append(owner, hint(0, "1", "Clue"))
        jobs.finish(owner)
        val id = owner.run.id
        mail(env = MockEnvironment()).dispatch()
        assertThat(messages).isEmpty()
        Executors.newFixedThreadPool(2).use { workers ->
            List(2) { workers.submit { mail().dispatch() } }.forEach { it.get() }
        }
        mail().dispatch()
        assertThat(messages.map { it.to }).containsExactlyInAnyOrder("a@example.org", "b@example.org")
        assertThat(messages.first().text).contains("/admin?tab=research&review=$id", "Hints: 1")
            .doesNotContain("expires")
        assertThat(messages.first().html).contains("research&amp;review=$id")
        ResearchReviews(repo, config).submit(id, "a")
        mail(24).dispatch()
        mail(24).dispatch()
        assertThat(messages).hasSize(3)
        assertThat(messages.last().to).isEqualTo("b@example.org")
        assertThat(messages.last().subject).contains("awaiting your review")
        assertThat(repo.control().pendingMail).isEmpty()
        jobs.manual(ManualRequest(UUID.randomUUID()))
        jobs.finish(jobs.claim()!!, "failure")
        assertThat(repo.control().pendingMail).isEmpty()

        val local = LocalEmailSender()
        val tomorrow = ResearchJobs(repo, Clock.fixed(start.plusSeconds(86400), ZoneOffset.UTC), listOf(pool),
            notifications = mail(24, local, MockEnvironment()))
        tomorrow.schedule()
        val failed = tomorrow.claim()!!
        tomorrow.finish(failed, "private exception detail")
        mail(24, local, MockEnvironment()).dispatch()
        val alert = requireNotNull(local.latest("a@example.org"))
        assertThat(alert.subject).contains("failed")
        assertThat(alert.text).contains(failed.run.id).doesNotContain("private exception detail")
        tomorrow.retry(failed.run.id)
        tomorrow.finish(tomorrow.claim()!!, "failed again")
        assertThat(repo.control().pendingMail).isEmpty()
        tomorrow.retry(failed.run.id)
        val retry = tomorrow.claim()!!
        tomorrow.append(retry, hint(0, retry.run.subjects.first().id, "Recovered"))
        tomorrow.finish(retry)
        mail(24, local, MockEnvironment()).dispatch()
        assertThat(local.latest("a@example.org")!!.subject).contains("ready")
    }
}
