import { apiFetch, API_BASE_URL } from "../../api";
import type { AppState } from "../../useAppState";
import { useEffect, useState } from "react";
import type { DailyScore } from "../../DailyScores";
import type { DailyState } from "../../DailyPlay";
import type { DailyHint, DailyStartResponse } from "./types";

const ATTEMPT_KEY = "sportsQuizRankedAttempt";

function forgetRankedAttempt() {
  sessionStorage.removeItem(ATTEMPT_KEY);
}

export function useDaily(app: AppState, onLoginRequired: () => void) {
  const {
    screen, setScreen, loading, setLoading, setError, currentUser, authRestoring,
    setReturnToDaily,
  } = app;

  const [dailyRanked, setDailyRanked] = useState(true);
  // --- Dev-only state ---
  const [devDailyDates, setDevDailyDates] = useState<string[]>([]);
  const [devSelectedDate, setDevSelectedDate] = useState("");

  // --- Daily challenge state ---
  const [dailySessionId, setDailySessionId] = useState<string | null>(null);
  const [dailyDate, setDailyDate] = useState("");
  const [dailyHints, setDailyHints] = useState<DailyHint[]>([]);
  const [dailyHintsRevealed, setDailyHintsRevealed] = useState(0);
  const [dailyCurrentHintIndex, setDailyCurrentHintIndex] = useState(0);
  const [dailyTotalHints, setDailyTotalHints] = useState(5);
  const [dailyServerScore, setDailyServerScore] = useState(1000);
  const [dailyServerScoreTime, setDailyServerScoreTime] = useState(0);
  const [dailyTimePenaltyPerSecond, setDailyTimePenaltyPerSecond] = useState(1);
  const [dailyLiveScore, setDailyLiveScore] = useState(1000);
  const [dailyAnswer, setDailyAnswer] = useState("");
  const [dailyFeedback, setDailyFeedback] = useState<string | null>(null);
  const [dailyFeedbackStatus, setDailyFeedbackStatus] = useState<"success" | "error" | null>(null);
  const [dailyFinalScore, setDailyFinalScore] = useState<number | null>(null);
  const [dailyElapsedSeconds, setDailyElapsedSeconds] = useState(0);
  const [dailyGaveUp, setDailyGaveUp] = useState(false);
  const [dailySubmittedScore, setDailySubmittedScore] = useState<DailyScore | null>(null);
  const [dailySubmissionLoading, setDailySubmissionLoading] = useState(false);
  const [dailySubmissionError, setDailySubmissionError] = useState<string | null>(null);
  const [leaderboardEnabled, setLeaderboardEnabled] = useState(false);
  const [dailyState, setDailyState] = useState<DailyState>("checking");
  const [practiceEnabled, setPracticeEnabled] = useState(false);
  const [dailyRefresh, refreshDaily] = useState(0);
  useEffect(() => {
    if (authRestoring || screen !== "home") {
      setDailyState("checking");
      return;
    }
    let controller: AbortController | undefined;
    let timer: number;
    async function check() {
      clearTimeout(timer);
      controller?.abort();
      controller = new AbortController();
      const { signal } = controller;
      setDailyState("checking");
      try {
        const response = await apiFetch(`${API_BASE_URL}/daily/features`, { signal });
        if (!response.ok) throw new Error();
        const info = await response.json();
        if (signal.aborted) return;
        setLeaderboardEnabled(info.leaderboardEnabled === true);
        setPracticeEnabled(import.meta.env.DEV && info.singleChallenge === false);
        setDailyState(info.completed === true ? "completed" : "available");
        if (info.date) setLeaderboardDate(info.date);
        if (info.nextResetAt) {
          const delay = info.nextResetAt - Date.now();
          timer = window.setTimeout(check, delay > 0 ? delay + 500 : 30000);
        }
      } catch {
        if (!signal.aborted) setDailyState("unavailable");
      }
    }
    void check();
    window.addEventListener("focus", check);
    window.addEventListener("pageshow", check);
    return () => {
      controller?.abort();
      clearTimeout(timer);
      window.removeEventListener("focus", check);
      window.removeEventListener("pageshow", check);
    };
  }, [authRestoring, screen, currentUser, dailyRefresh]);

  const [leaderboardDate, setLeaderboardDate] = useState(() =>
    new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date())
  );

  const submitDailyScore = async () => {
    if (!dailySessionId || !currentUser || dailySubmissionLoading) return;
    setDailySubmissionLoading(true);
    setDailySubmissionError(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/daily/scores`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sessionId: dailySessionId })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.message || "Could not submit score.");
      setDailySubmittedScore(data as DailyScore);
    } catch (err) {
      setDailySubmissionError(err instanceof Error ? err.message : "Could not submit score.");
    } finally {
      setDailySubmissionLoading(false);
    }
  };

  useEffect(() => {
    if (screen !== "daily") return;
    const interval = window.setInterval(() => {
      const elapsed = Math.floor((Date.now() - dailyServerScoreTime) / 1000);
      setDailyLiveScore(Math.max(0, dailyServerScore - elapsed * dailyTimePenaltyPerSecond));
    }, 500);
    return () => window.clearInterval(interval);
  }, [screen, dailyServerScore, dailyServerScoreTime, dailyTimePenaltyPerSecond]);

  useEffect(() => {
    if (!import.meta.env.DEV || !practiceEnabled) return;
    apiFetch(`${API_BASE_URL}/daily/dates`)
      .then((r) => r.ok ? r.json() : [])
      .then((dates: string[]) => {
        setDevDailyDates(dates);
        if (dates.length > 0) setDevSelectedDate(dates[dates.length - 1]);
      })
      .catch(() => {});
  }, [practiceEnabled]);

  const resetDaily = () => {
    setDailySubmittedScore(null);
    setDailySubmissionError(null);
    setReturnToDaily(false);
    setDailySessionId(null);
    setDailyDate("");
    setDailyHints([]);
    setDailyHintsRevealed(0);
    setDailyCurrentHintIndex(0);
    setDailyTotalHints(5);
    setDailyServerScore(1000);
    setDailyServerScoreTime(0);
    setDailyLiveScore(1000);
    setDailyAnswer("");
    setDailyFeedback(null);
    setDailyFeedbackStatus(null);
    setDailyFinalScore(null);
    setDailyGaveUp(false);
    setDailyElapsedSeconds(0);
  };

  const applyDailyStart = (payload: DailyStartResponse) => {
    setDailySubmittedScore(payload.submittedScore); setDailySubmissionError(null); setReturnToDaily(false);
    setDailySessionId(payload.sessionId); setDailyDate(payload.date); setDailyHints(payload.hints);
    setDailyHintsRevealed(payload.hintsRevealed); setDailyCurrentHintIndex(Math.max(0, payload.hintsRevealed - 1));
    setDailyTotalHints(payload.totalHints); setDailyServerScore(payload.estimatedScore); setDailyServerScoreTime(Date.now());
    setDailyTimePenaltyPerSecond(payload.timePenaltyPerSecond); setDailyLiveScore(payload.estimatedScore);
    setDailyAnswer(""); setDailyFeedback(null); setDailyFeedbackStatus(null); setDailyFinalScore(payload.finalScore);
    setDailyGaveUp(payload.gaveUp); setDailyRanked(payload.ranked);
    setDailyElapsedSeconds(payload.elapsedSeconds);
    if (payload.ranked && !payload.completed) sessionStorage.setItem(ATTEMPT_KEY, payload.sessionId);
    else forgetRankedAttempt();
    setScreen(payload.completed ? "daily-done" : "daily");
  };

  useEffect(() => {
    if (screen === "daily-done") forgetRankedAttempt();
  }, [screen]);

  const resumeRankedAttempt = async (isCancelled: () => boolean) => {
    const id = sessionStorage.getItem(ATTEMPT_KEY);
    if (!id) return;
    const response = await apiFetch(`${API_BASE_URL}/daily/sessions/${encodeURIComponent(id)}`);
    if (isCancelled()) return;
    if (!response.ok) return forgetRankedAttempt();
    const attempt: DailyStartResponse = await response.json();
    if (!isCancelled()) applyDailyStart(attempt);
  };

  const startDaily = async (date?: string, practice = false) => {
    if (authRestoring) return;
    setLoading(true); setError(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/daily`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ date, practice })
      });
      const payload = await response.json();
      if (!practice && response.status === 401) {
        onLoginRequired(); return;
      }
      if (!response.ok) throw new Error(payload.message || "No daily challenge available today.");
      applyDailyStart(payload as DailyStartResponse);
    } catch (err) { setError(err instanceof Error ? err.message : "Could not start challenge."); }
    finally { setLoading(false); }
  };

  const requestDailyHint = async () => {
    if (!dailySessionId || loading) return;
    setLoading(true);
    setError(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/daily/hint`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sessionId: dailySessionId })
      });
      if (!response.ok) {
        const payload = (await response.json()) as { message?: string };
        throw new Error(payload.message || "Could not get next hint.");
      }
      const payload = (await response.json()) as {
        hints: DailyHint[];
        hintsRevealed: number;
        totalHints: number;
        estimatedScore: number;
      };
      const now = Date.now();
      setDailyHints(payload.hints);
      setDailyHintsRevealed(payload.hintsRevealed);
      setDailyCurrentHintIndex(payload.hintsRevealed - 1);
      setDailyTotalHints(payload.totalHints);
      setDailyServerScore(payload.estimatedScore);
      setDailyServerScoreTime(now);
      setDailyLiveScore(payload.estimatedScore);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unexpected error.");
    } finally {
      setLoading(false);
    }
  };

  const submitDailyAnswer = async () => {
    if (!dailySessionId || loading) return;
    const trimmed = dailyAnswer.trim();
    if (!trimmed) {
      setError("Enter a name before submitting.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/daily/answer`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sessionId: dailySessionId, answer: trimmed })
      });
      if (!response.ok) {
        const payload = (await response.json()) as { message?: string };
        throw new Error(payload.message || "Could not submit answer.");
      }
      const payload = (await response.json()) as {
        correct: boolean;
        score: number | null;
        elapsedSeconds: number;
        submittedScore: DailyScore | null;
      };
      if (payload.correct) {
        setDailySubmittedScore(payload.submittedScore);
        setDailyFinalScore(payload.score ?? 0);
        setDailyElapsedSeconds(payload.elapsedSeconds);
        setDailyGaveUp(false);
        setScreen("daily-done");
      } else {
        setDailyFeedbackStatus("error");
        setDailyFeedback("Not quite — try again!");
        setDailyAnswer("");
        window.setTimeout(() => {
          setDailyFeedback(null);
          setDailyFeedbackStatus(null);
        }, 1200);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unexpected error.");
    } finally {
      setLoading(false);
    }
  };

  const giveUpDaily = async () => {
    if (!dailySessionId || loading) return;
    setLoading(true);
    setError(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/daily/give-up`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sessionId: dailySessionId })
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.message || "Could not end challenge.");
      setDailySubmittedScore(payload.submittedScore ?? null);
      setDailyGaveUp(true);
      setDailyElapsedSeconds(payload.elapsedSeconds);
      setDailyFinalScore(0);
      setScreen("daily-done");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unexpected error.");
    } finally {
      setLoading(false);
    }
  };

  return {
    dailyRanked, devDailyDates, devSelectedDate, setDevSelectedDate, dailySessionId,
    dailyDate, dailyHints, dailyHintsRevealed, dailyCurrentHintIndex,
    setDailyCurrentHintIndex, dailyTotalHints, dailyLiveScore, dailyAnswer, setDailyAnswer,
    dailyFeedback, dailyFeedbackStatus, dailyFinalScore, dailyElapsedSeconds, dailyGaveUp,
    dailySubmittedScore, dailySubmissionLoading, dailySubmissionError, leaderboardEnabled,
    dailyState, practiceEnabled, refreshDaily, leaderboardDate, setLeaderboardDate,
    submitDailyScore, resetDaily, resumeRankedAttempt, forgetRankedAttempt,
    startDaily, requestDailyHint,
    submitDailyAnswer, giveUpDaily,
  };
}

export type Daily = ReturnType<typeof useDaily>;
