package com.elliotmoose.Sports.Quiz.common.mail

import com.fasterxml.jackson.module.kotlin.jacksonObjectMapper
import com.fasterxml.jackson.module.kotlin.readValue
import org.springframework.core.io.ClassPathResource
import org.springframework.web.util.HtmlUtils
import java.net.URI

/** Shared by the SES sender and the local development inbox. */
object AccountEmails {
    private data class Theme(val name: String, val suffix: String, val styles: Map<String, String>)
    private val theme = ClassPathResource("branding/theme.json").inputStream.use {
        jacksonObjectMapper().readValue<Theme>(it)
    }
    private val template = ClassPathResource("branding/account-email.html")
        .inputStream.bufferedReader().use { it.readText() }
    private val placeholder = Regex("""\{\{([a-z-]+)}}""")

    fun verify(to: String, link: String, minutes: Long) = render(
        to, link, minutes, "Welcome", "Verify your email",
        "Confirm the password you chose when you signed up to activate your account and start saving scores.",
        "Verify email", "If you didn’t create this account, you can ignore this email."
    )

    fun reset(to: String, link: String, minutes: Long) = render(
        to, link, minutes, "Account recovery", "Reset your password",
        "Choose a new password to get back into your account. This will sign you out on all devices.",
        "Reset password", "If you didn’t request a reset, ignore this email. Your password will stay the same."
    )

    fun research(to: String, link: String, title: String, description: String, action: String) = render(
        to, link, null, "Scheduled research", title, description, action,
        "You received this email because your account is a research administrator."
    )

    private fun render(to: String, link: String, minutes: Long?, label: String, title: String,
                       description: String, action: String, note: String): EmailMessage {
        val uri = URI(link)
        require(uri.scheme in setOf("https", "http") && uri.host != null) { "Invalid account link" }
        val subject = "$title · ${theme.name}${theme.suffix}"
        val expiry = if (minutes == null) "Sign in with your administrator account to open this batch."
            else "This link works once and expires in $minutes " + if (minutes == 1L) "minute." else "minutes."
        val text = "$subject\n\n$description\n\n$action\n$link\n\n$expiry\n\n$note"
        val fields = theme.styles + mapOf(
            "name" to theme.name, "suffix" to theme.suffix, "subject" to subject,
            "label" to label, "title" to title, "description" to description,
            "action" to action, "link" to link, "expiry" to expiry, "note" to note
        )
        val html = placeholder.replace(template) {
            HtmlUtils.htmlEscape(fields.getValue(it.groupValues[1]), "UTF-8")
        }
        return EmailMessage(to, subject, text, html)
    }
}
