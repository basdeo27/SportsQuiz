import { ResultShare } from "../../ResultShare";
import { QuizImage } from "../../QuizImage";
import type { AppState } from "../../useAppState";
import type { Quiz } from "./useQuiz";

type Props = {
  app: AppState;
  quiz: Quiz;
  goHome: () => void;
};

export function QuizResults({ app, quiz, goHome }: Props) {
  const {
    screen, setScreen,
  } = app;
  const {
    quizType, quizYear, quizId, correctCount, incorrectCount,
    skippedCount, hintedCount, reviewData, aiSummary, aiSummaryLoading, quizResultDate,
    fetchReviewData, quizImageAlt,
  } = quiz;

  return (
    <>
      {screen === "complete" && (
        <section className="card hero">
          <p className="eyebrow">All done</p>
          <h1>Quiz complete</h1>
          {quizYear !== null && <p className="supporting">{quizYear} face quiz</p>}
          <p className="supporting">
            You answered {correctCount} right, {incorrectCount} wrong, and{" "}
            {skippedCount} skipped. {hintedCount} hint
            {hintedCount === 1 ? "" : "s"} used.
          </p>
          {reviewData ? <ResultShare key={quizId} result={{ mode: quizType === "LOGO" ? "logos" : "faces",
            date: quizResultDate, score: reviewData.score,
            hintsUsed: reviewData.questions.filter(question => question.hinted).length,
            elapsedSeconds: reviewData.elapsedSeconds, correctCount: reviewData.correctCount,
            totalQuestions: reviewData.totalQuestions }} /> : <p role="status">Preparing your result…</p>}
          <p className="supporting">
            Want another run? Change the leagues or go again.
          </p>
          <div className="stack">
            <button className="primary-button" onClick={() => fetchReviewData(true)}>
              Review Results
            </button>
            <button className="primary-button" onClick={() => setScreen("setup")}>
              New Quiz
            </button>
            <button className="ghost-button" onClick={goHome}>
              Back Home
            </button>
          </div>
        </section>
      )}

      {screen === "review" && (
        <section className="card review">
          <div className="review__header">
            <h2>Quiz Results</h2>
            <button className="ghost-button" onClick={goHome}>
              Back Home
            </button>
          </div>
          {reviewData && (
            <div className="review__summary">
              <div className="review__stat">
                <span className="review__label">Score</span>
                <span className="review__value">{reviewData.score}</span>
              </div>
              <div className="review__stat">
                <span className="review__label">Accuracy</span>
                <span className="review__value">
                  {Math.round(
                    (reviewData.correctCount / reviewData.totalQuestions) * 100
                  )}
                  %
                </span>
              </div>
              <div className="review__stat">
                <span className="review__label">Time</span>
                <span className="review__value">{reviewData.elapsedSeconds}s</span>
              </div>
            </div>
          )}
          <div className="ai-summary">
            {aiSummaryLoading ? (
              <div className="ai-summary__loading">
                <span className="ai-summary__dot" />
                <span className="ai-summary__dot" />
                <span className="ai-summary__dot" />
              </div>
            ) : aiSummary ? (
              <p className="ai-summary__text">{aiSummary}</p>
            ) : null}
          </div>
          <div className="review__list">
            {reviewData?.questions.map((result, index) => (
              <article key={result.id} className="review__item">
                <div className="review__meta">
                  <span>Question {index + 1}</span>
                  <span className="tag">{result.league}</span>
                </div>
                <div className="review__content">
                  <div className="review__logo">
                    <QuizImage src={result.logoUrl} alt={`${result.league} ${quizImageAlt}`} />
                  </div>
                  <div className="review__answers">
                    <div className="review__row">
                      <span className="review__label">Your answer</span>
                      <span
                        className={`review__value ${
                          result.skipped
                            ? "is-skipped"
                            : result.correct
                            ? "is-correct"
                            : "is-wrong"
                        }`}
                      >
                        {result.skipped
                          ? "Skipped"
                          : result.submittedAnswer || "No answer"}
                      </span>
                    </div>
                    <div className="review__row">
                      <span className="review__label">Hint used</span>
                      <span className="review__value">
                        {result.hinted ? "Yes" : "No"}
                      </span>
                    </div>
                    <div className="review__row">
                      <span className="review__label">Correct answer</span>
                      <span className="review__value">
                        {result.fullName}
                      </span>
                    </div>
                  </div>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
