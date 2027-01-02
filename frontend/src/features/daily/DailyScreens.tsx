import { ResultShare } from "../../ResultShare";
import { DailyScores } from "../../DailyScores";
import { DailyHintContent } from "./DailyHintContent";
import { API_BASE_URL, API_ROOT } from "../../api";
import type { AppState } from "../../useAppState";
import type { Daily } from "./useDaily";
import type { DailyHintSource } from "./types";

function resolveHintUrl(hint: { url: string; source: DailyHintSource }): string {
  if (hint.source === "LOCAL") {
    return `${API_ROOT}/${hint.url.replace(/^\//, "")}`;
  }
  return hint.url;
}

type Props = {
  app: AppState;
  daily: Daily;
  goHome: () => void;
};

export function DailyScreens({ app, daily, goHome }: Props) {
  const {
    screen, setScreen, loading, error, currentUser,
  } = app;
  const {
    dailyRanked, dailySessionId, dailyDate, dailyHints, dailyHintsRevealed,
    dailyCurrentHintIndex, setDailyCurrentHintIndex, dailyTotalHints, dailyLiveScore,
    dailyAnswer, setDailyAnswer, dailyFeedback, dailyFeedbackStatus, dailyFinalScore,
    dailyElapsedSeconds, dailyGaveUp, dailySubmittedScore, dailySubmissionLoading,
    dailySubmissionError, leaderboardEnabled, leaderboardDate, setLeaderboardDate,
    submitDailyScore, resetDaily, requestDailyHint, submitDailyAnswer, giveUpDaily,
  } = daily;

  return (
    <>
      {screen === "daily" && (
        <section className="card daily">
          <div className="daily__header">
            <div><p className="eyebrow">{!leaderboardEnabled ? "Daily challenge" : dailyRanked ? "Ranked challenge" : "Unranked challenge"} / {dailyDate}</p><h1>Who's the athlete?</h1></div>
            <div className="daily__score"><span className="daily__score-label"><span className="status-dot" />Live score</span>
              <strong>{dailyLiveScore.toLocaleString()}<small>pts</small></strong></div>
          </div>
          <div className="daily__progress" aria-label={`${dailyHintsRevealed} of ${dailyTotalHints} clues revealed`}>
            {Array.from({ length: dailyTotalHints }, (_, index) => <span key={index} className={index < dailyHintsRevealed ? "is-revealed" : ""} />)}
          </div>
          <div className="daily__hint-viewer">
            <div className="daily__hint-nav">
              <button
                className="ghost-button daily__hint-nav-btn"
                type="button"
                onClick={() => setDailyCurrentHintIndex((i) => i - 1)}
                disabled={dailyCurrentHintIndex === 0}
              >
                ‹ Prev
              </button>
              <span className="daily__hint-counter">
                Hint {dailyCurrentHintIndex + 1} of {dailyTotalHints}
              </span>
              {dailyCurrentHintIndex < dailyHintsRevealed - 1 ? (
                <button
                  className="ghost-button daily__hint-nav-btn"
                  type="button"
                  onClick={() => setDailyCurrentHintIndex((i) => i + 1)}
                >
                  Next ›
                </button>
              ) : dailyHintsRevealed < dailyTotalHints ? (
                <button
                  className="ghost-button daily__hint-nav-btn"
                  type="button"
                  onClick={requestDailyHint}
                  disabled={loading}
                >
                  {loading ? "..." : "Next Hint ›"}
                </button>
              ) : (
                <span className="daily__hint-nav-btn daily__hint-nav-btn--placeholder" />
              )}
            </div>
            <div className="daily__hint">
              {(() => {
                const hint = dailyHints[dailyCurrentHintIndex];
                if (!hint) return null;
                if (hint.type === "IMAGE") {
                  const src = resolveHintUrl(hint);
                  return (
                    <img
                      className="daily__hint-media"
                      src={src}
                      alt={`Hint ${dailyCurrentHintIndex + 1}`}
                    />
                  );
                }
                if (hint.type === "AUDIO") {
                  const src = resolveHintUrl(hint);
                  return (
                    <audio
                      className="daily__hint-media daily__hint-media--audio"
                      controls
                      src={src}
                      key={src}
                    />
                  );
                }
                if (hint.type === "VIDEO") {
                  const src = resolveHintUrl(hint);
                  return (
                    <video
                      className="daily__hint-media"
                      controls
                      src={src}
                      key={src}
                    />
                  );
                }
                return <DailyHintContent hint={hint} />;
              })()}
            </div>
          </div>
          <form
            className="quiz__form"
            onSubmit={(e) => { e.preventDefault(); submitDailyAnswer(); }}
          >
            <input
              type="text"
              aria-label="Athlete name"
              placeholder="Name the athlete..."
              value={dailyAnswer}
              onChange={(e) => setDailyAnswer(e.target.value)}
              disabled={loading}
              autoFocus
            />
            <div className="quiz__actions">
              <button className="primary-button" type="submit" disabled={loading}>
                {loading ? "Checking..." : "Submit"}
              </button>
              <button
                className="ghost-button"
                type="button"
                onClick={giveUpDaily}
                disabled={loading}
              >
                Give Up
              </button>
            </div>
          </form>
          {dailyFeedback && (
            <div className={`message ${dailyFeedbackStatus ?? "error"}`}>
              {dailyFeedback}
            </div>
          )}
          {error && <div className="message error">{error}</div>}
        </section>
      )}

      {screen === "daily-done" && (
        <section className="card hero">
          <p className="eyebrow">Daily Challenge — {dailyDate}</p>
          <h1>{dailyGaveUp ? "Better luck tomorrow!" : "Correct!"}</h1>
          <ResultShare key={dailySessionId} result={{ mode: "daily", date: dailyDate,
            score: dailySubmittedScore?.score ?? dailyFinalScore ?? 0,
            hintsUsed: dailySubmittedScore?.hintsRevealed ?? dailyHintsRevealed, totalHints: dailyTotalHints,
            elapsedSeconds: dailySubmittedScore?.elapsedSeconds ?? dailyElapsedSeconds,
            ranked: leaderboardEnabled ? dailyRanked : undefined, gaveUp: dailyGaveUp }} />
          {(dailyRanked || leaderboardEnabled) && <div className="daily-submit">
            {!dailyRanked ? <p className="supporting">Your result is unranked. Only challenges started while signed in count toward the leaderboard.</p>
              : dailySubmittedScore ? <p className="message success">Saved to your daily history{leaderboardEnabled && " and leaderboard"}. This is your score for the day.</p>
              : <><p className="supporting">Your attempt is complete. Retry saving if the connection was interrupted.</p>
                <button className="primary-button" disabled={dailySubmissionLoading} onClick={submitDailyScore}>Retry saving score</button></>}
            {dailySubmissionError && <p className="message error" role="alert">{dailySubmissionError}</p>}
          </div>}
          <div className="stack">
            {leaderboardEnabled && <button className="primary-button" disabled={dailySubmissionLoading} onClick={() => { setLeaderboardDate(dailyDate); setScreen("daily-leaderboard"); }}>
              View daily leaderboard
            </button>}
            <button className="ghost-button" onClick={() => { resetDaily(); goHome(); }}>
              Back Home
            </button>
          </div>
        </section>
      )}

      {leaderboardEnabled && screen === "daily-leaderboard" && (
        <section className="card leaderboard-page">
          <div className="page-heading"><div><p className="eyebrow">The daily standings</p>
          <h1>Every point counts<span className="accent">.</span></h1>
          <p className="supporting">One challenge. One score per player. See who set the pace.</p></div></div>
          <div className="leaderboard-toolbar">
            <label htmlFor="leaderboard-date">Challenge date</label>
            <input id="leaderboard-date" type="date" value={leaderboardDate}
              onChange={(event) => { if (event.target.value) setLeaderboardDate(event.target.value); }} />
            <button className="ghost-button" onClick={goHome}>Back Home</button>
          </div>
          <DailyScores apiBase={API_BASE_URL} date={leaderboardDate} signedIn={!!currentUser} />
        </section>
      )}
    </>
  );
}
