import { useAppState } from "./useAppState";
import { useDaily } from "./features/daily/useDaily";
import { useAccount } from "./features/account/useAccount";
import { useQuiz } from "./features/quiz/useQuiz";
import { AppHeader } from "./AppHeader";
import { Home } from "./Home";
import { AuthScreens } from "./features/account/AuthScreens";
import { AccountPage } from "./features/account/AccountPage";
import { QuizSetup } from "./features/quiz/QuizSetup";
import { QuizPlay } from "./features/quiz/QuizPlay";
import { QuizResults } from "./features/quiz/QuizResults";
import { DailyScreens } from "./features/daily/DailyScreens";

export default function App() {
  const app = useAppState();
  const daily = useDaily(app, () => {
    account.clearAuthFields();
    app.setReturnToDaily(true);
    app.setScreen("login");
  });
  const account = useAccount(app, daily);
  const quiz = useQuiz(app);

  const goHome = () => {
    app.setReturnToDaily(false);
    daily.forgetRankedAttempt();
    quiz.resetQuiz();
    app.setScreen("home");
  };

  return (
    <div className={`app app--${app.screen}`}>
      <a className="skip-link" href="#main-content">Skip to content</a>
      <AppHeader app={app} account={account} leaderboardEnabled={daily.leaderboardEnabled} goHome={goHome} />
      <main className="app__main" id="main-content" tabIndex={-1}>
        <Home app={app} daily={daily} authNotice={account.authNotice} />
        <AuthScreens app={app} account={account} leaderboardEnabled={daily.leaderboardEnabled} goHome={goHome} />
        <AccountPage app={app} account={account} goHome={goHome} />
        <QuizSetup app={app} quiz={quiz} goHome={goHome} />
        <QuizPlay app={app} quiz={quiz} />
        <QuizResults app={app} quiz={quiz} goHome={goHome} />
        <DailyScreens app={app} daily={daily} goHome={goHome} />
      </main>
    </div>
  );
}
