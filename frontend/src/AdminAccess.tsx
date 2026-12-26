export type AccessState = "checking" | "signedOut" | "forbidden" | "unavailable" | "disabled" | "allowed";

export function accessState(status: number, research: boolean, enabled?: boolean): AccessState {
  if (status === 401) return "signedOut";
  if (status === 403) return "forbidden";
  if (status !== 200 || typeof enabled !== "boolean") return "unavailable";
  return research && !enabled ? "disabled" : "allowed";
}

const notices = {
  checking: ["Checking access…", ""],
  signedOut: ["Sign in required", "Sign in with an administrator account on the quiz homepage, then return here."],
  forbidden: ["Admin access required", "Your account doesn’t have access to this page. You can still play all the quizzes."],
  unavailable: ["Couldn’t check access", "Please try again in a moment."],
  disabled: ["Research is turned off", "Enable QUIZ_RESEARCH_ENABLED on the server to manage research here."]
};

export function AdminNotice({ state }: { state: Exclude<AccessState, "allowed"> }) {
  const [title, message] = notices[state];
  return <section className="admin-notice" role="status">
    <h1>{title}</h1>
    {message && <p>{message}</p>}
    {state !== "checking" && <div>
      <a href="/">{state === "signedOut" ? "Go to quiz homepage" : "Back to quiz"}</a>
      {state === "unavailable" && <button onClick={() => location.reload()}>Try again</button>}
    </div>}
  </section>;
}
