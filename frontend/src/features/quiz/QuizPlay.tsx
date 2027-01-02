import { QuizImage } from "../../QuizImage";
import type { AppState } from "../../useAppState";
import type { Quiz } from "./useQuiz";

type Props = {
  app: AppState;
  quiz: Quiz;
};

export function QuizPlay({ app, quiz }: Props) {
  const {
    screen, loading, error,
  } = app;
  const {
    quizType, quizYear, questions, currentIndex, answer, setAnswer, feedback,
    feedbackStatus, hintsByQuestion, answerInputRef, currentQuestion, submitAnswer,
    skipQuestion, requestHint, quizTypeLabel, quizImageAlt,
  } = quiz;

  return (
    <>
      {screen === "quiz" && currentQuestion && (
        <section className="card quiz">
          <div className="quiz__meta">
            <span>
              Question {currentIndex + 1} of {questions.length}
            </span>
            <span className="tag">
              {currentQuestion.league} · {quizTypeLabel}{quizYear !== null ? ` · ${quizYear}` : ""}
            </span>
          </div>
          <div className="logo-frame">
            <QuizImage
              src={currentQuestion.logoUrl}
              alt={`${currentQuestion.league} ${quizImageAlt}`}
            />
          </div>
          <form
            className="quiz__form"
            onSubmit={(event) => {
              event.preventDefault();
              submitAnswer();
            }}
          >
            <input
              type="text"
              aria-label={quizType === "LOGO" ? "Team name" : "Player name"}
              placeholder={
                quizType === "LOGO"
                  ? "Type the team name..."
                  : "Type the player name..."
              }
              value={answer}
              onChange={(event) => setAnswer(event.target.value)}
              disabled={loading}
              ref={answerInputRef}
            />
            <div className="quiz__actions">
              <button className="primary-button" type="submit" disabled={loading}>
                {loading ? "Checking..." : "Submit"}
              </button>
              <button
                className="ghost-button"
                type="button"
                onClick={skipQuestion}
                disabled={loading}
              >
                Skip
              </button>
              <button
                className="ghost-button"
                type="button"
                onClick={requestHint}
                disabled={loading || Boolean(hintsByQuestion[currentQuestion.id])}
              >
                {hintsByQuestion[currentQuestion.id] ? "Hint used" : "Hint"}
              </button>
            </div>
          </form>
          {hintsByQuestion[currentQuestion.id] && (
            <div className="message hint">
              {hintsByQuestion[currentQuestion.id]}
            </div>
          )}
          {feedback && (
            <div className={`message ${feedbackStatus ?? "success"}`}>
              {feedback}
            </div>
          )}
          {error && <div className="message error">{error}</div>}
        </section>
      )}
    </>
  );
}
