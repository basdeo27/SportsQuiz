import { DailyScores } from "../../DailyScores";
import { API_BASE_URL } from "../../api";
import type { AppState } from "../../useAppState";
import type { Account } from "./useAccount";

type Props = {
  app: AppState;
  account: Account;
  goHome: () => void;
};

export function AccountPage({ app, account, goHome }: Props) {
  const {
    screen, currentUser,
  } = app;
  const {
    accountHistory, accountHistoryLoading, accountHistoryHasMore, loadMoreHistory,
    formatDate,
  } = account;

  return (
    <>
      {screen === "account" && currentUser && (
        <section className="card account-page">
          <div className="account-page__header">
            <h2>My Account</h2>
            <button className="ghost-button" onClick={goHome}>
              Back Home
            </button>
          </div>

          <div className="account-page__profile">
            <div className="account-page__field">
              <span className="account-page__label">Nickname</span>
              <span className="account-page__value">{currentUser.nickname}</span>
            </div>
            <div className="account-page__field">
              <span className="account-page__label">Email</span>
              <span className="account-page__value">{currentUser.email ?? currentUser.username}</span>
            </div>
            <div className="account-page__field">
              <span className="account-page__label">Member since</span>
              <span className="account-page__value">{formatDate(currentUser.createdAtMillis)}</span>
            </div>
          </div>

          <div className="account-page__history">
            <h3 className="account-page__section-title">Daily Challenge History</h3>
            <DailyScores apiBase={API_BASE_URL} signedIn history />
          </div>

          <div className="account-page__history">
            <h3 className="account-page__section-title">Quiz History</h3>
            {accountHistoryLoading && accountHistory.length === 0 ? (
              <p className="account-page__empty">Loading...</p>
            ) : accountHistory.length === 0 ? (
              <p className="account-page__empty">No quizzes yet. Start a quiz to see your history here.</p>
            ) : (
              <>
                <div className="account-page__history-list">
                  {accountHistory.map((item) => (
                    <div key={item.quizId} className="account-page__history-item">
                      <div className="account-page__history-tags">
                        <span className="tag">{item.quizType === "LOGO" ? "Logos" : "Faces"}</span>
                        <span className="tag">{item.difficulty.charAt(0) + item.difficulty.slice(1).toLowerCase()}</span>
                      </div>
                      <div className="account-page__history-score">{item.score} pts</div>
                      <div className="account-page__history-date">{formatDate(item.completedAtMillis)}</div>
                    </div>
                  ))}
                </div>
                {accountHistoryHasMore && (
                  <button
                    className="ghost-button account-page__load-more"
                    onClick={loadMoreHistory}
                    disabled={accountHistoryLoading}
                  >
                    {accountHistoryLoading ? "Loading..." : "Load more"}
                  </button>
                )}
              </>
            )}
          </div>
        </section>
      )}
    </>
  );
}
