export type DailyState = "checking" | "available" | "completed" | "unavailable";

type Props = {
  state: DailyState;
  loading: boolean;
  showSignInTip: boolean;
  start: () => void;
  retry: () => void;
};

export function DailyPlay({ state, loading, showSignInTip, start, retry }: Props) {
  const completed = state === "completed";
  const unavailable = state === "unavailable";
  return <>
    <p>{completed ? "You’ve finished today’s challenge. Come back tomorrow for a new athlete." :
      unavailable ? "We couldn’t check today’s challenge. Please try again." :
      "Guess the mystery athlete. Use fewer clues and answer faster to earn more points."}</p>
    {showSignInTip && state === "available" && <p>Sign in before playing to join the leaderboard.</p>}
    <button className="primary-button" onClick={unavailable ? retry : start}
      disabled={loading || completed || state === "checking"}>
      {completed ? "Completed today" : unavailable ? "Try again" : state === "checking" ? "Checking challenge…" :
        loading ? "Getting your challenge…" : "Play today's challenge"}
      <span aria-hidden="true">{completed ? "✓" : "→"}</span>
    </button>
  </>;
}
