import { apiFetch, API_BASE_URL } from "../../api";
import type { AppState } from "../../useAppState";
import { useEffect, useMemo, useRef, useState } from "react";
import type { QuizQuestion, QuizResponse, QuizReviewResponse } from "./types";
import { useQuizSetup } from "./useQuizSetup";

export function useQuiz(app: AppState) {
  const {
    screen, setScreen, loading, setLoading, setError, currentUser,
  } = app;

  const setup = useQuizSetup(app);
  const {
    quizType, faceYear, faceQuizMode, faceTeamOptions, selectedFaceTeamIds,
    selectedLeagues, numberOfQuestions, difficulty,
  } = setup;

  const [quizYear, setQuizYear] = useState<number | null>(null);
  const [quizId, setQuizId] = useState("");
  const [questions, setQuestions] = useState<QuizQuestion[]>([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [answer, setAnswer] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [feedbackStatus, setFeedbackStatus] = useState<"success" | "error" | null>(
    null
  );
  const [correctCount, setCorrectCount] = useState(0);
  const [incorrectCount, setIncorrectCount] = useState(0);
  const [skippedCount, setSkippedCount] = useState(0);
  const [hintedCount, setHintedCount] = useState(0);
  const [attemptsByQuestion, setAttemptsByQuestion] = useState<
    Record<string, number>
  >({});
  const [reviewData, setReviewData] = useState<QuizReviewResponse | null>(null);
  const [aiSummary, setAiSummary] = useState<string | null>(null);
  const [aiSummaryLoading, setAiSummaryLoading] = useState(false);
  const [hintsByQuestion, setHintsByQuestion] = useState<Record<string, string>>(
    {}
  );
  const answerInputRef = useRef<HTMLInputElement | null>(null);
  const [quizResultDate, setQuizResultDate] = useState("");

  const currentQuestion = useMemo(
    () => questions[currentIndex],
    [questions, currentIndex]
  );

  useEffect(() => {
    if (screen === "quiz" && answerInputRef.current) {
      answerInputRef.current.focus();
    }
  }, [screen, currentIndex]);

  const resetQuiz = () => {
    setQuizId("");
    setQuestions([]);
    setCurrentIndex(0);
    setAnswer("");
    setFeedback(null);
    setFeedbackStatus(null);
    setCorrectCount(0);
    setIncorrectCount(0);
    setSkippedCount(0);
    setAttemptsByQuestion({});
    setReviewData(null);
    setAiSummary(null);
    setAiSummaryLoading(false);
    setHintsByQuestion({});
    setHintedCount(0);
    setup.resetSetup();
    setError(null);
  };

  const startQuiz = async () => {
    if (quizType === "FACE" && faceYear === null) {
      setError("Choose an available roster year first.");
      return;
    }
    const selectedTeams = faceTeamOptions.filter((team) =>
      selectedFaceTeamIds.has(team.teamId)
    );
    const leaguesForRequest =
      quizType === "FACE" && faceQuizMode === "TEAM"
        ? Array.from(new Set(selectedTeams.map((team) => team.league)))
        : Array.from(selectedLeagues);

    if (quizType === "FACE" && faceQuizMode === "TEAM") {
      if (selectedFaceTeamIds.size === 0) {
        setError("Pick at least one team to begin.");
        return;
      }
    } else if (selectedLeagues.size === 0) {
      setError("Pick at least one league to begin.");
      return;
    }

    setLoading(true);
    setError(null);
    setFeedback(null);
    setFeedbackStatus(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/quiz`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          leagues: leaguesForRequest,
          numberOfQuestions,
          difficulty,
          type: quizType,
          ...(quizType === "FACE" ? { year: faceYear } : {}),
          teamIds:
            quizType === "FACE" && faceQuizMode === "TEAM"
              ? Array.from(selectedFaceTeamIds)
              : [],
          ...(currentUser ? { accountId: currentUser.id } : {})
        })
      });

      if (!response.ok) {
        const payload = (await response.json()) as { message?: string };
        throw new Error(payload.message || "Failed to create quiz.");
      }

      const payload = (await response.json()) as QuizResponse;
      setQuizId(payload.quizId);
      setQuizYear(payload.year);
      setQuestions(payload.questions);
      setCurrentIndex(0);
      setAnswer("");
      setCorrectCount(0);
      setIncorrectCount(0);
      setSkippedCount(0);
      setAttemptsByQuestion({});
      setReviewData(null);
      setHintsByQuestion({});
      setHintedCount(0);
      setScreen("quiz");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unexpected error.");
    } finally {
      setLoading(false);
    }
  };

  const submitAnswer = async () => {
    if (!currentQuestion || loading) {
      return;
    }
    const submittedAnswer = answer.trim();
    if (!submittedAnswer) {
      setError("Enter a team name before submitting.");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/quiz/answer`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          quizId,
          questionId: currentQuestion.id,
          answer: submittedAnswer,
          hintUsed: Boolean(hintsByQuestion[currentQuestion.id])
        })
      });

      if (!response.ok) {
        const payload = (await response.json()) as { message?: string };
        throw new Error(payload.message || "Failed to submit answer.");
      }

      const payload = (await response.json()) as {
        correct: boolean;
        correctAnswer: string;
        attemptsRemaining?: number;
        shouldAdvance?: boolean;
      };
      const newAttempts = (attemptsByQuestion[currentQuestion.id] ?? 0) + 1;
      setAttemptsByQuestion((prev) => ({
        ...prev,
        [currentQuestion.id]: newAttempts
      }));

      const shouldAdvance =
        payload.shouldAdvance ??
        (difficulty === "EASY" ? payload.correct || newAttempts >= 2 : true);
      const attemptsRemaining =
        payload.attemptsRemaining ??
        (difficulty === "EASY" ? Math.max(0, 2 - newAttempts) : 0);
      if (payload.correct) {
        setCorrectCount((prev) => prev + 1);
        setFeedbackStatus("success");
        setFeedback("Correct!");
      } else {
        setFeedbackStatus("error");
        setFeedback(
          attemptsRemaining === 1 ? "Not quite. Last chance!" : "Not quite."
        );
      }

      setAnswer("");

      if (shouldAdvance) {
        if (!payload.correct) {
          setIncorrectCount((prev) => prev + 1);
        }

        window.setTimeout(() => {
          setFeedback(null);
          setFeedbackStatus(null);
          const nextIndex = currentIndex + 1;
          if (nextIndex >= questions.length) {
            setQuizResultDate(new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date()));
            setScreen("complete");
            fetchReviewData(false);
          } else {
            setCurrentIndex(nextIndex);
          }
        }, 650);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unexpected error.");
    } finally {
      setLoading(false);
    }
  };

  const skipQuestion = async () => {
    if (!currentQuestion || loading) {
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/quiz/skip`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          quizId,
          questionId: currentQuestion.id,
          hintUsed: Boolean(hintsByQuestion[currentQuestion.id])
        })
      });

      if (!response.ok) {
        const payload = (await response.json()) as { message?: string };
        throw new Error(payload.message || "Failed to skip question.");
      }

      setSkippedCount((prev) => prev + 1);
      setFeedbackStatus("error");
      setFeedback("Skipped.");

      window.setTimeout(() => {
        setFeedback(null);
        setFeedbackStatus(null);
        const nextIndex = currentIndex + 1;
        if (nextIndex >= questions.length) {
          setQuizResultDate(new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date()));
          setScreen("complete");
          fetchReviewData(false);
        } else {
          setCurrentIndex(nextIndex);
        }
      }, 400);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unexpected error.");
    } finally {
      setLoading(false);
    }
  };

  const requestHint = () => {
    if (!currentQuestion || loading) {
      return;
    }
    if (hintsByQuestion[currentQuestion.id]) {
      return;
    }
    const hintText =
      currentQuestion.hints?.[difficulty]?.find((hint) => hint.trim().length > 0) ??
      "No hint available.";
    setHintsByQuestion((prev) => ({
      ...prev,
      [currentQuestion.id]: hintText
    }));
    setHintedCount((prev) => prev + 1);
  };

  const fetchAiSummary = async (id: string) => {
    setAiSummaryLoading(true);
    setAiSummary(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/ai/quiz-summary`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ quizId: id }),
      });
      if (!response.ok) return;
      const payload = (await response.json()) as { summary: string };
      setAiSummary(payload.summary);
    } catch {
      // silent — AI summary is non-critical
    } finally {
      setAiSummaryLoading(false);
    }
  };

  const fetchReviewData = async (showReview: boolean) => {
    if (!quizId) {
      return;
    }
    setLoading(true);
    setError(null);
    fetchAiSummary(quizId);
    try {
      const response = await apiFetch(`${API_BASE_URL}/quiz/${quizId}`);
      if (!response.ok) {
        const payload = (await response.json()) as { message?: string };
        throw new Error(payload.message || "Failed to load quiz review.");
      }
      const payload = (await response.json()) as QuizReviewResponse;
      setReviewData(payload);
      if (showReview) {
        setScreen("review");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unexpected error.");
    } finally {
      setLoading(false);
    }
  };

  const quizTypeLabel = quizType === "LOGO" ? "Logos" : "Faces";
  const quizImageAlt = quizType === "LOGO" ? "team logo" : "player headshot";

  return {
    setup, quizType, quizYear, quizId, questions, currentIndex,
    answer, setAnswer, feedback, feedbackStatus, correctCount, incorrectCount, skippedCount,
    hintedCount, reviewData, aiSummary, aiSummaryLoading, hintsByQuestion, answerInputRef,
    quizResultDate, currentQuestion, resetQuiz, startQuiz, submitAnswer, skipQuestion,
    requestHint, fetchReviewData, quizTypeLabel, quizImageAlt,
  };
}

export type Quiz = ReturnType<typeof useQuiz>;
