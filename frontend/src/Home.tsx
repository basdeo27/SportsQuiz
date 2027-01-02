import { DailyPlay } from "./DailyPlay";
import type { AppState } from "./useAppState";
import type { Daily } from "./features/daily/useDaily";

type Props = {
  app: AppState;
  daily: Daily;
  authNotice: string | null;
};

export function Home({ app, daily, authNotice }: Props) {
  const {
    screen, setScreen, loading, error, setError, currentUser, authRestoring,
  } = app;
  const {
    devDailyDates, devSelectedDate, setDevSelectedDate, leaderboardEnabled, dailyState,
    practiceEnabled, refreshDaily, startDaily,
  } = daily;

  return (
    <>
      {screen === "home" && (
        <section className="home" aria-label="Quiz games">
          <div className="home__games">
            <article className="game-card">
              <div className="eyebrow">
                <svg aria-hidden="true" viewBox="0 0 24 24">
                  <rect x="3" y="5" width="18" height="16" rx="3" />
                  <path d="M7 3v4m10-4v4M3 10h18M9 15l2 2 4-4" />
                </svg>
                Daily challenge
              </div>
              <h2>Athlete of the day</h2>
              <DailyPlay state={dailyState} loading={loading || authRestoring}
                showSignInTip={leaderboardEnabled && !currentUser}
                start={() => startDaily()} retry={() => refreshDaily(n => n + 1)} />
            </article>
            <article className="game-card game-card--custom">
              <div className="eyebrow">
                <svg aria-hidden="true" viewBox="0 0 24 24">
                  <path d="M3 7h4m6 0h8M3 17h8m6 0h4" />
                  <circle cx="10" cy="7" r="3" /><circle cx="14" cy="17" r="3" />
                </svg>
                Custom quiz
              </div>
              <h2>Build a quiz</h2>
              <p>Identify team logos or player faces. Choose your leagues, difficulty and number of questions.</p>
              <button className="primary-button" onClick={() => setScreen("mode")}>
                Choose a quiz type<span aria-hidden="true">→</span>
              </button>
            </article>
          </div>
          {leaderboardEnabled && (
            <button className="ghost-button home__standings" onClick={() => { setError(null); setScreen("daily-leaderboard"); }}>
              View daily leaderboard <span aria-hidden="true">→</span>
            </button>
          )}
          {authNotice && <p className="message success">{authNotice}</p>}
          {error && <p className="message error" role="alert">{error}</p>}
          {import.meta.env.DEV && practiceEnabled && devDailyDates.length > 0 && (
            <div className="dev-daily">
              <span className="dev-daily__label">Practice</span>
              <select
                className="dev-daily__select"
                value={devSelectedDate}
                onChange={(e) => setDevSelectedDate(e.target.value)}
              >
                {devDailyDates.map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </select>
              <button
                className="ghost-button dev-daily__play"
                onClick={() => startDaily(devSelectedDate, true)}
                disabled={loading || !devSelectedDate}
              >
                Practice
              </button>
            </div>
          )}
        </section>
      )}
    </>
  );
}
