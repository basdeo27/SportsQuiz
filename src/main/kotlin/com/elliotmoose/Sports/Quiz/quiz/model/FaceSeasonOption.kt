package com.elliotmoose.Sports.Quiz.quiz.model

/** Year is the season start year for leagues spanning two calendar years. */
data class FaceSeasonOption(
    val year: Int,
    val label: String,
    val leagues: List<League>,
    val complete: Boolean,
    val notes: String,
    @get:com.fasterxml.jackson.annotation.JsonProperty(access = com.fasterxml.jackson.annotation.JsonProperty.Access.WRITE_ONLY)
    val directory: String = ""
)

fun List<FaceSeasonOption>.defaultRosterYear(currentYear: Int = java.time.Year.now().value): Int? =
    firstOrNull { it.year == currentYear }?.year ?: maxOfOrNull { it.year }
