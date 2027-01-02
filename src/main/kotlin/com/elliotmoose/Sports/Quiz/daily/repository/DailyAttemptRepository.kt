package com.elliotmoose.Sports.Quiz.daily.repository

import com.elliotmoose.Sports.Quiz.daily.model.DailySession
import com.elliotmoose.Sports.Quiz.daily.model.DailyEntry
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty
import org.springframework.stereotype.Repository
import java.util.concurrent.ConcurrentHashMap

interface DailyAttemptRepository {
    fun pick(date: String): DailyEntry?
    fun savePick(entry: DailyEntry, expiresAtSeconds: Long): DailyEntry
    fun createIfAbsent(session: DailySession): DailySession
    fun find(id: String): DailySession?
    fun replace(expectedVersion: Long, updated: DailySession): Boolean
}

@Repository
@ConditionalOnProperty(prefix = "quiz", name = ["storage"], havingValue = "local", matchIfMissing = true)
class LocalDailyAttemptRepository : DailyAttemptRepository {
    private val picks = ConcurrentHashMap<String, DailyEntry>()
    override fun pick(date: String) = picks[date]
    override fun savePick(entry: DailyEntry, expiresAtSeconds: Long) = picks.putIfAbsent(entry.date, entry) ?: entry

    private val attempts = ConcurrentHashMap<String, DailySession>()
    override fun createIfAbsent(session: DailySession): DailySession = attempts.putIfAbsent(session.id, session) ?: session
    override fun find(id: String): DailySession? = attempts[id]
    override fun replace(expectedVersion: Long, updated: DailySession): Boolean {
        var replaced = false
        attempts.computeIfPresent(updated.id) { _, previous ->
            if (previous.version == expectedVersion) { replaced = true; updated } else previous
        }
        return replaced
    }
}
