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

    override fun eligible(run: ResearchRun, approvals: Map<String, Int>): Boolean {
        val eligible = eligibleKeys(approvals)
        return run.subjects.drop(run.candidates.size / run.settings.candidatesPerSubject)
            .all { eligible(athleteKey(format.topic, it.id)) }
    }

    override val emptyMessage = "No eligible players here. Try All leagues or check outstanding all-star reviews."

    override fun select(settings: ResearchSettings, cursor: Int, approvals: Map<String, Int>): Selection {
        val eligible = eligibleKeys(approvals)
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

    override fun workerFields(run: ResearchRun) = mapOf(
        "athletes" to run.subjects,
        "hintsPerAthlete" to run.settings.candidatesPerSubject
    )

    override fun validateCandidate(run: ResearchRun, candidate: JsonNode) {
        val player = run.subjects[run.candidates.size / run.settings.candidatesPerSubject]
        check(candidate.path("athleteId").textValue() == player.id)
        val source = candidate.get("source")
        check(source == null || source.isNull || (source.isTextual && source.asText().startsWith("https://")
            && source.asText().toByteArray().size <= 200))
        val text = candidate.path("text").textValue()
        check(!text.isNullOrBlank() && text.toByteArray().size <= 400)
        check(candidate.fieldNames().asSequence().all { it in setOf("index", "athleteId", "source", "text") })
    }
}
