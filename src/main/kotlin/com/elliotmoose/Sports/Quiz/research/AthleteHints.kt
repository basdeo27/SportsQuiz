package com.elliotmoose.Sports.Quiz.research

internal object AthleteHints {
    fun workerInput(run: ResearchRun): Map<String, Any> {
        check(run.format == ResearchFormat()) { "Unsupported research format" }
        return mapOf(
            "format" to run.format,
            "runId" to run.id,
            "athletes" to run.athletes,
            "resumeAt" to run.hints.size,
            "hintsPerAthlete" to run.settings.hintsPerAthlete
        )
    }

    fun append(run: ResearchRun, hint: ResearchHint): ResearchRun {
        check(run.format == ResearchFormat())
        check(hint.index == run.hints.size && hint.index < run.expected)
        check(hint.athleteId == run.athletes[hint.index / run.settings.hintsPerAthlete].id)
        check(hint.source == null || (hint.source.startsWith("https://") && hint.source.toByteArray().size <= 200))
        check(hint.text.isNotBlank() && hint.text.toByteArray().size <= 400)
        return run.copy(hints = run.hints + hint)
    }
}
