import { PasswordRecovery } from "../../PasswordRecovery";
import type { AppState } from "../../useAppState";
import type { Account } from "./useAccount";

type Props = {
  app: AppState;
  account: Account;
  leaderboardEnabled: boolean;
  goHome: () => void;
};

export function AuthScreens({ app, account, leaderboardEnabled, goHome }: Props) {
  const {
    screen, setScreen, loading, error, setError, returnToDaily,
  } = app;
  const {
    authEmail, setAuthEmail, authPassword, setAuthPassword, resetToken, setResetToken,
    authPendingEmail, setAuthPendingEmail, authVerificationToken, authVerifyPassword,
    setAuthVerifyPassword, authNotice, setAuthNotice, authNickname, setAuthNickname,
    clearAuthFields, login, register, confirmVerification, resendVerification,
  } = account;

  return (
    <>
      {screen === "password-recovery" && (
        <PasswordRecovery token={resetToken} initialEmail={authEmail} onLogin={(email, changed) => {
          clearAuthFields();
          setAuthEmail(email);
          if (changed) setAuthNotice("Password changed. Log in with your new password.");
          setScreen("login");
        }} />
      )}

      {screen === "login" && (
        <section className="card hero">
          <p className="eyebrow">Welcome back</p>
          <h1>Log in</h1>
          {returnToDaily && leaderboardEnabled && <p className="supporting">Log in before starting your ranked attempt. Returning players resume their existing challenge.</p>}
          {authNotice && <p className="message success" role="status">{authNotice}</p>}
          <form
            className="quiz__form"
            onSubmit={(e) => { e.preventDefault(); login(); }}
          >
            <input
              type="text"
              aria-label="Email address"
              autoComplete="username"
              placeholder={import.meta.env.DEV ? "Email (or user in development)" : "Email address"}
              value={authEmail}
              onChange={(e) => setAuthEmail(e.target.value)}
              disabled={loading}
              autoFocus
            />
            <input
              type="password"
              aria-label="Password"
              autoComplete="current-password"
              placeholder="Password"
              value={authPassword}
              onChange={(e) => setAuthPassword(e.target.value)}
              disabled={loading}
            />
            {error && <div className="message error">{error}</div>}
            <div className="quiz__actions">
              <button className="primary-button" type="submit" disabled={loading}>
                {loading ? "Logging in..." : "Login"}
              </button>
              <button
                className="ghost-button"
                type="button"
                onClick={() => { clearAuthFields(); setScreen("register"); }}
              >
                Create account
              </button>
              <button className="ghost-button" type="button" disabled={loading} onClick={() => {
                setAuthPassword(""); setAuthNotice(null); setError(null); setResetToken(null); setScreen("password-recovery");
              }}>Forgot password?</button>
              <button className="ghost-button" type="button" onClick={goHome}>
                Back
              </button>
            </div>
          </form>
        </section>
      )}

      {screen === "register" && (
        <section className="card hero">
          <p className="eyebrow">Join the quiz</p>
          <h1>Create account</h1>
          <form
            className="quiz__form"
            onSubmit={(e) => { e.preventDefault(); register(); }}
          >
            <input
              type="email"
              required
              aria-label="Email address"
              autoComplete="username"
              placeholder="Email address"
              value={authEmail}
              onChange={(e) => setAuthEmail(e.target.value)}
              disabled={loading}
              autoFocus
            />
            <input
              type="password"
              aria-label="Password (at least 8 characters)"
              autoComplete="new-password"
              placeholder="Password (min. 8 characters)"
              value={authPassword}
              onChange={(e) => setAuthPassword(e.target.value)}
              disabled={loading}
            />
            <input
              type="text"
              aria-label="Nickname (your display name)"
              autoComplete="nickname"
              placeholder="Nickname (your display name)"
              value={authNickname}
              onChange={(e) => setAuthNickname(e.target.value)}
              disabled={loading}
            />
            {error && <div className="message error">{error}</div>}
            <div className="quiz__actions">
              <button className="primary-button" type="submit" disabled={loading}>
                {loading ? "Creating account..." : "Create account"}
              </button>
              <button
                className="ghost-button"
                type="button"
                onClick={() => { clearAuthFields(); setScreen("login"); }}
              >
                Already have an account?
              </button>
              <button className="ghost-button" type="button" onClick={goHome}>
                Back
              </button>
            </div>
          </form>
        </section>
      )}

      {screen === "verify-email" && (
        <section className="card hero">
          <p className="eyebrow">One last step</p><h1>Check your email</h1>
          <p className="supporting">{authVerificationToken ? "Confirm the password you chose for this account to finish verifying your email." : "Use the verification link in your inbox to activate your account. Check your spam folder too."}</p>
          {authVerificationToken && <form className="quiz__form" onSubmit={(event) => { event.preventDefault(); void confirmVerification(); }}>
            <input type="password" aria-label="Account password" autoComplete="current-password" placeholder="Your account password"
              value={authVerifyPassword} onChange={(event) => setAuthVerifyPassword(event.target.value)} required disabled={loading} />
            <button className="primary-button" disabled={loading} type="submit">{loading ? "Verifying..." : "Verify email and log in"}</button>
          </form>}
          <form className="quiz__form" onSubmit={(event) => { event.preventDefault(); void resendVerification(); }}>
            <input type="email" aria-label="Email address" placeholder="Email address" required value={authPendingEmail}
              onChange={(event) => setAuthPendingEmail(event.target.value)} disabled={loading} />
            <button className="primary-button" disabled={loading || !authPendingEmail} type="submit">{loading ? "Sending..." : "Resend verification email"}</button>
            <button className="ghost-button" type="button" onClick={() => { clearAuthFields(); setScreen("login"); }}>Back to login</button>
          </form>
          {authNotice && <p className="message success">{authNotice}</p>}
          {error && <p className="message error" role="alert">{error}</p>}
        </section>
      )}
    </>
  );
}
