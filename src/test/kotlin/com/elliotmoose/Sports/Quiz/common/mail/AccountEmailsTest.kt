package com.elliotmoose.Sports.Quiz.common.mail

import com.fasterxml.jackson.module.kotlin.jacksonObjectMapper
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Test
import org.mockito.kotlin.argumentCaptor
import org.mockito.kotlin.mock
import org.mockito.kotlin.verify
import software.amazon.awssdk.services.sesv2.SesV2Client
import software.amazon.awssdk.services.sesv2.model.SendEmailRequest
import java.io.File

class AccountEmailsTest {
    private val email = "player@example.test"

    @Test
    fun `both emails use site styles with the same action in HTML and plain text`() {
        val theme = jacksonObjectMapper().readTree(javaClass.getResource("/branding/theme.json"))
        val origin = "https://example.test/"
        val token = "a".repeat(43)
        val verify = "$origin?verifyEmail=$token"
        val reset = "$origin#resetPassword=$token"
        val messages = mapOf(
            verify to AccountEmails.verify(email, verify, 15),
            reset to AccountEmails.reset(email, reset, 30)
        )
        for ((link, message) in messages) {
            val expiry = if (link == reset) "30 minutes" else "15 minutes"
            assertThat(message.html).contains("href=\"$link\"", expiry, theme["name"].asText(),
                theme["styles"]["accent"].asText(), theme["styles"]["surface"].asText())
                .doesNotContain("{{", "<script", email, "var(--")
            assertThat(message.text).contains(link, expiry)
            assertThat(message.subject).doesNotContain(token)
            val file = if (link == reset) "reset" else "verify"
            File("build/reports/email-preview/$file.html").apply { parentFile.mkdirs(); writeText(message.html) }
        }
    }

    @Test
    fun `SES includes both formats and escapes query separators only in HTML`() {
        val link = "https://example.test/?verifyEmail=example&source=test"
        val message = AccountEmails.verify(email, link, 1)
        val client = mock<SesV2Client>()
        SesEmailConfiguration().emailSender(client, EmailProperties()).send(message)
        val sent = argumentCaptor<SendEmailRequest>()
        verify(client).sendEmail(sent.capture())
        val body = sent.firstValue.content().simple().body()
        assertThat(body.html().data()).contains("verifyEmail=example&amp;source=test", "1 minute.")
        assertThat(body.text().data()).contains(link)
        assertThat(body.html().charset()).isEqualTo("UTF-8")
    }
}
