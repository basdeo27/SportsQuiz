import { useState } from "react";
import { apiFetch } from "./api";

type Props = {
  initialEmail: string;
  token: string | null;
  onLogin: (email: string, changed: boolean) => void;
};

export function PasswordRecovery({ initialEmail, token, onLogin }: Props) {
  const [email, setEmail] = useState(initialEmail);
  const [reset, setReset] = useState(Boolean(token));
  const [sent, setSent] = useState(false);
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (busy) return;
    setError("");
    if (reset && password !== confirmation) return setError("Passwords do not match.");
    if (reset && (!password.trim() || password.length < 8 || new TextEncoder().encode(password).length > 72)) {
      return setError("Use at least 8 characters and at most 72 UTF-8 bytes.");
    }
    setBusy(true);
    try {
      const base = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
      const action = reset ? "reset-password" : "forgot-password";
      const response = await apiFetch(`${base}/v0/account/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(reset ? { token, password } : { email: email.trim() })
      });
      if (!response.ok) {
        if (response.status === 429) return setError("Too many attempts. Wait a few minutes and try again.");
        if (response.status === 400) return setError(reset ? "This link is invalid or expired. Request a new one." : "Enter a valid email address.");
        throw new Error();
      }
      if (reset) onLogin("", true);
      else setSent(true);
    } catch {
      setError("Could not reach password recovery. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="card hero">
    <p className="eyebrow">Account recovery</p>
    <h1>{reset ? "Choose a new password" : sent ? "Check your inbox" : "Forgot your password?"}</h1>
    <p className="supporting" role="status">{reset
      ? "Use at least 8 characters. Changing your password signs you out on all devices."
      : sent ? "If an account matches that email, a link will arrive shortly. It expires in 30 minutes. Check your spam folder too."
      : "Enter your account email and we’ll send you a password reset link."}</p>
    <form className="quiz__form" onSubmit={event => { event.preventDefault(); void submit(); }}>
      {reset ? <>
        <input type="password" aria-label="New password" placeholder="New password" autoComplete="new-password"
          minLength={8} required disabled={busy} value={password} onChange={e => setPassword(e.target.value)} />
        <input type="password" aria-label="Confirm new password" placeholder="Confirm new password" autoComplete="new-password"
          minLength={8} required disabled={busy} value={confirmation} onChange={e => setConfirmation(e.target.value)} />
      </> : !sent && <input type="email" aria-label="Email address" placeholder="Email address" autoComplete="email"
        maxLength={254} required disabled={busy} value={email} onChange={e => setEmail(e.target.value)} />}
      {error && <div role="alert" className="message error">{error}</div>}
      {!sent && <button className="primary-button" disabled={busy} type="submit">
        {busy ? "Please wait…" : reset ? "Change password" : "Send reset link"}
      </button>}
      {(sent || reset) && <button className="ghost-button" type="button" disabled={busy} onClick={() => {
        setPassword(""); setConfirmation(""); setError(""); setSent(false); setReset(false);
      }}>{reset ? "Request a new link" : "Try another email"}</button>}
      <button className="ghost-button" type="button" disabled={busy} onClick={() => onLogin(email, false)}>Back to login</button>
    </form>
  </section>;
}
