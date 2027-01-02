import { SiteBrand } from "./SiteBrand";
import type { AppState } from "./useAppState";
import type { Account } from "./features/account/useAccount";

type Props = {
  app: AppState;
  account: Account;
  leaderboardEnabled: boolean;
  goHome: () => void;
};

export function AppHeader({ app, account, leaderboardEnabled, goHome }: Props) {
  const {
    screen, setScreen, setError, currentUser,
  } = app;
  const {
    isAdmin, accountPanelOpen, setAccountPanelOpen, accountHistory, accountHistoryLoading,
    accountHistoryHasMore, accountPanelRef, loadMoreHistory, clearAuthFields, logout,
    formatDate,
  } = account;

  return (
    <header className="app__header">
      <SiteBrand onHome={goHome} />
      {screen !== "quiz" && screen !== "daily" && (screen !== "home" || leaderboardEnabled || isAdmin) && <nav className="app__nav" aria-label="Main navigation">
        <button aria-current={screen === "home" ? "page" : undefined} onClick={goHome}>Play</button>
        {leaderboardEnabled && <button aria-current={screen === "daily-leaderboard" ? "page" : undefined}
          onClick={() => { setError(null); setScreen("daily-leaderboard"); }}>Leaderboard</button>}
        {isAdmin && <a href="/admin">Admin</a>}
      </nav>}
      <div className="app__header-actions">
        {(screen === "quiz" || screen === "daily") && (
          <button className="ghost-button" onClick={goHome}>
            Exit Quiz
          </button>
        )}
        {currentUser ? (
          <div className="account-menu" ref={accountPanelRef}>
            <button
              className="ghost-button account-menu__trigger"
              aria-expanded={accountPanelOpen}
              aria-controls="account-menu-panel"
              onClick={() => setAccountPanelOpen((prev) => !prev)}
            >
              <span className="account-avatar" aria-hidden="true">{currentUser.nickname.slice(0, 1).toUpperCase()}</span>
              {currentUser.nickname}
            </button>
            {accountPanelOpen && (
              <div className="account-panel" id="account-menu-panel">
                <div className="account-panel__header">
                  <span className="account-panel__nickname">{currentUser.nickname}</span>
                </div>
                <div className="account-panel__history">
                  <p className="account-panel__section-label">Recent Quizzes</p>
                  {accountHistoryLoading && accountHistory.length === 0 ? (
                    <p className="account-panel__empty">Loading...</p>
                  ) : accountHistory.length === 0 ? (
                    <p className="account-panel__empty">No quizzes yet.</p>
                  ) : (
                    <>
                      {accountHistory.map((item) => (
                        <div key={item.quizId} className="account-panel__quiz-item">
                          <div className="account-panel__quiz-top">
                            <span className="tag">{item.quizType === "LOGO" ? "Logos" : "Faces"}</span>
                            <span className="account-panel__score">{item.score} pts</span>
                          </div>
                          <div className="account-panel__quiz-date">{formatDate(item.completedAtMillis)}</div>
                        </div>
                      ))}
                      {accountHistoryHasMore && (
                        <button
                          className="ghost-button account-panel__load-more"
                          onClick={loadMoreHistory}
                          disabled={accountHistoryLoading}
                        >
                          {accountHistoryLoading ? "Loading..." : "Load more"}
                        </button>
                      )}
                    </>
                  )}
                </div>
                <div className="account-panel__footer">
                  <button
                    className="ghost-button account-panel__footer-btn"
                    onClick={() => { setAccountPanelOpen(false); setScreen("account"); }}
                  >
                    My Account
                  </button>
                  <button className="ghost-button account-panel__footer-btn account-panel__logout" onClick={logout}>
                    Log out
                  </button>
                </div>
              </div>
            )}
          </div>
        ) : (
          screen === "home" && (
            <button className="ghost-button" onClick={() => { clearAuthFields(); setScreen("login"); }}>
              Login
            </button>
          )
        )}
      </div>
    </header>
  );
}
