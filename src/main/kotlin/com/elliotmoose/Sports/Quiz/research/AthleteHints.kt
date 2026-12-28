package com.elliotmoose.Sports.Quiz.research

import com.fasterxml.jackson.databind.JsonNode

fun athleteKey(topic: String, id: String) = if (topic == "all") id else "$topic:$id"

class AthleteHints(
    topic: String,
    private val pools: Map<String, List<ResearchSubject>>,
    private val stars: Set<String>
) : ResearchHandler {
    constructor(players: List<ResearchSubject>) : this("nhl", mapOf("nhl" to players), emptySet())

    override val format = ResearchFormat(topic = topic)
    override val scheduleKey = if (topic == "nhl") "default" else "athlete_$topic"

    private fun eligibleKeys(approvals: Map<String, Int>): (String) -> Boolean {
        val starsFirst = stars.any { (approvals[it] ?: 0) < 5 }
        return { key -> (approvals[key] ?: 0) < 5 && (!starsFirst || key in stars) }
    }

    override fun validateSettings(settings: ResearchSettings) {
        settings.categories?.let { validate(it.keys.all { key -> key in standardDossier }, "Unknown category") }
    }

    override fun plan(settings: ResearchSettings, cursor: Int, control: ResearchControl, target: String?): Selection {
        val categories = settings.categories ?: return super.plan(settings, cursor, control, target)
        fun missing(key: String) = categories.mapValues { (kind, n) ->
            n - if (settings.missingOnly) control.categoryCounts[key]?.get(kind) ?: 0 else 0
        }.filterValues { it > 0 }
        val selection = if (target != null) {
            validate(settings.subjectCount == 1, "Choose one athlete")
            Selection(listOf(resolveTarget(target)), cursor)
        } else selectDossiers(settings, cursor, control.approvalCounts) { missing(it).isNotEmpty() }
        val plans = selection.subjects.associate { it.id to missing(athleteKey(format.topic, it.id)) }
        if (plans.values.any { it.isEmpty() }) throw ResearchError(org.springframework.http.HttpStatus.CONFLICT,
            "All requested categories are covered.")
        return selection.copy(plans = plans)
    }

    private fun resolveTarget(id: String): ResearchSubject {
        val league = if (format.topic == "all") id.substringBefore(":") else format.topic
        val player = pools[league]?.find { athleteKey(league, it.id) == athleteKey(format.topic, id) }
            ?: throw ResearchError(org.springframework.http.HttpStatus.BAD_REQUEST, "Unknown athlete")
        return player.copy(id = id)
    }

    override fun eligible(run: ResearchRun, approvals: Map<String, Int>): Boolean {
        if (run.plans.isNotEmpty()) return true
        val eligible = eligibleKeys(approvals)
        return run.subjects.drop(run.progress / run.settings.candidatesPerSubject)
            .all { eligible(athleteKey(format.topic, it.id)) }
    }

    override val emptyMessage = "No eligible players here. Try All leagues or check outstanding all-star reviews."

    override fun select(settings: ResearchSettings, cursor: Int, approvals: Map<String, Int>): Selection {
        val eligible = eligibleKeys(approvals)
        return choose(settings, cursor, eligible)
    }

    private fun selectDossiers(settings: ResearchSettings, cursor: Int, approvals: Map<String, Int>,
                       needed: (String) -> Boolean): Selection {
        val starsFirst = stars.any { (approvals[it] ?: 0) < 5 }
        return choose(settings, cursor) { key -> (!starsFirst || key in stars) && needed(key) }
    }

    private fun choose(settings: ResearchSettings, cursor: Int, eligible: (String) -> Boolean): Selection {
        val available = pools.mapNotNull { (league, players) ->
            players.mapNotNull { player ->
                val key = athleteKey(league, player.id)
                when {
                    !eligible(key) -> null
                    format.topic == "all" -> player.copy(id = key)
                    else -> player
                }
            }.takeIf { it.isNotEmpty() }
        }
        // Round robin among leagues. Never repeat a player to fill a short batch.
        val batch = linkedMapOf<String, ResearchSubject>()
        val limit = (available.maxOfOrNull { it.size } ?: 0) * available.size
        var offset = 0
        while (batch.size < settings.subjectCount && offset < limit) {
            val position = cursor + offset++
            val league = available[position % available.size]
            val player = league[(position / available.size) % league.size]
            batch[player.id] = player
        }
        return Selection(batch.values.toList(), cursor + offset)
    }

    override fun workerFields(run: ResearchRun) = mapOf<String, Any>(
        "athletes" to run.subjects,
        "hintsPerAthlete" to run.settings.candidatesPerSubject,
        "candidateIndex" to run.candidates.size,
        "partialHints" to run.candidates.takeLast(run.progress % run.settings.candidatesPerSubject)
    ) + if (run.plans.isEmpty()) emptyMap() else mapOf(
        "plans" to run.plans, "gaps" to run.gaps,
        "partialHints" to run.candidates.filter { it.path("athleteId").asText() == run.subjects.getOrNull(run.completedSubjects)?.id },
        "completedSubjects" to run.completedSubjects,
        "guide" to org.springframework.core.io.ClassPathResource("research/research-specification.md")
            .inputStream.bufferedReader().use { it.readText() }
    )

    override fun complete(run: ResearchRun) = run.progress == run.expected && run.candidates.isNotEmpty()

    override fun recordGap(run: ResearchRun, event: JsonNode): ResearchRun {
        val candidate = event
        if (run.plans.isNotEmpty()) {
            val id = run.subjects[run.completedSubjects].id
            val kind = candidate.path("category").asText()
            val n = candidate.required("shortfall")
            val saved = run.candidates.count { it.path("athleteId").asText() == id && it.path("category").asText() == kind }
            val gaps = run.gaps[id].orEmpty()
            check(candidate.path("athleteId").asText() == id && kind !in gaps && n.isInt && n.intValue() > 0 &&
                n.intValue() == run.plans.getValue(id).getValue(kind) - saved)
            return run.copy(gaps = run.gaps + (id to (gaps + (kind to n.intValue()))),
                shortfalls = run.shortfalls + (id to ((run.shortfalls[id] ?: 0) + n.intValue())))
        }
        val width = run.settings.candidatesPerSubject
        val player = run.subjects[run.progress / width]
        val missing = width - run.progress % width
        check(candidate.path("athleteId").asText() == player.id && player.id !in run.shortfalls)
        check(candidate.path("shortfall").isInt && candidate.path("shortfall").intValue() == missing)
        return run.copy(shortfalls = run.shortfalls + (player.id to missing))
    }

    override fun validateCandidate(run: ResearchRun, candidate: JsonNode) {
        val player = run.subjects[run.completedSubjects]
        check(candidate.path("athleteId").textValue() == player.id)
        val source = candidate.get("source")
        check(source == null || source.isNull || (source.isTextual && source.asText().startsWith("https://")
            && source.asText().toByteArray().size <= 380))
        val text = candidate.path("text").textValue()
        check(!text.isNullOrBlank() && text.toByteArray().size <= 400)
        val category = candidate.get("category")?.textValue()
        val plan = run.plans[player.id]
        if (plan != null) {
            check(category != null && candidate.path("difficulty").asText() in setOf("Hard", "Medium", "Easy"))
            check(candidate.path("note").asText().isNotBlank())
        }
        if (category != null) {
            check(category in standardDossier)
            val saved = run.candidates.count { it.path("athleteId").asText() == player.id && it.path("category").asText() == category }
            check(saved + (run.gaps[player.id]?.get(category) ?: 0) < (plan?.get(category) ?: if (plan == null) 1 else 0))
        }
        if (candidate.has("note")) check(candidate.required("note").isTextual && candidate.path("note").asText().toByteArray().size <= 220)
        check(candidate.toString().toByteArray().size <= 740)
        check(candidate.fieldNames().asSequence().all { it in setOf("index", "athleteId", "source", "text", "category", "note", "difficulty") })
    }
}
