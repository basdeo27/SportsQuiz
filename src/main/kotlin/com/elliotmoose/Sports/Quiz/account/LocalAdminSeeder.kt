package com.elliotmoose.Sports.Quiz.account

import com.elliotmoose.Sports.Quiz.account.model.Account
import com.elliotmoose.Sports.Quiz.account.repository.AccountRepository
import org.springframework.boot.context.event.ApplicationReadyEvent
import org.springframework.context.annotation.Profile
import org.springframework.context.event.EventListener
import org.springframework.security.crypto.password.PasswordEncoder
import org.springframework.stereotype.Component

@Component
@Profile("local & !prod")
class LocalAdminSeeder(
    private val accounts: AccountRepository,
    private val encoder: PasswordEncoder
) {
    @EventListener(ApplicationReadyEvent::class)
    fun seed() {
        val id = "00000000-0000-4000-8000-000000000002"
        val email = "admin@localhost.test"
        if (accounts.findById(id) != null || accounts.findByEmail(email) != null) return
        accounts.create(Account(id = id, username = "local-admin", nickname = "Local Admin",
            email = email, emailVerified = true, passwordHash = encoder.encode("admin")))
    }
}
