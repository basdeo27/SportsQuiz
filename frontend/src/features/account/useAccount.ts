import { apiFetch, API_BASE_URL } from "../../api";
import type { AppState } from "../../useAppState";
import { useEffect, useCallback, useRef, useState } from "react";
import { accessState } from "../../AdminAccess";
import type { AccountResponse } from "../../useAppState";
import type { League, QuizType, QuizDifficulty } from "../quiz/types";
import type { Daily } from "../daily/useDaily";

type QuizHistoryItem = {
  quizId: string;
  userId: string;
  quizType: QuizType;
  difficulty: QuizDifficulty;
  leagues: League[];
  score: number;
  correctCount: number;
  totalQuestions: number;
  completedAtMillis: number;
};

type QuizHistoryResponse = {
  results: QuizHistoryItem[];
  hasMore: boolean;
};

const formatDate = (millis: number) =>
  new Date(millis).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });

export function useAccount(app: AppState, daily: Pick<Daily, "resumeRankedAttempt" | "forgetRankedAttempt" | "startDaily">) {
  const {
    setScreen, setLoading, setError, currentUser, setCurrentUser, setAuthRestoring,
    returnToDaily,
  } = app;

  const [adminId, setAdminId] = useState<string | null>(null);
  const isAdmin = !!currentUser && currentUser.id === adminId;
  useEffect(() => {
    setAdminId(null);
    if (!currentUser) return;
    const controller = new AbortController();
    const { signal } = controller;
    apiFetch(`${API_BASE_URL}/monitoring/admin-access`, { signal })
      .then(async response => {
        const info = response.ok ? await response.json() : null;
        if (!signal.aborted && accessState(response.status, false, info?.researchEnabled) === "allowed") {
          setAdminId(currentUser.id);
        }
      })
      .catch(() => { /* Keep the optional admin link hidden if access cannot be verified. */ });
    return () => controller.abort();
  }, [currentUser]);

  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [resetToken, setResetToken] = useState<string | null>(null);
  const [authPendingEmail, setAuthPendingEmail] = useState("");
  const [authVerificationToken, setAuthVerificationToken] = useState<string | null>(null);
  const [authVerifyPassword, setAuthVerifyPassword] = useState("");
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [authNickname, setAuthNickname] = useState("");
  const [accountPanelOpen, setAccountPanelOpen] = useState(false);
  const [accountHistory, setAccountHistory] = useState<QuizHistoryItem[]>([]);
  const [accountHistoryLoading, setAccountHistoryLoading] = useState(false);
  const [accountHistoryHasMore, setAccountHistoryHasMore] = useState(false);
  const accountPanelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    const query = new URLSearchParams(window.location.search);
    const reset = new URLSearchParams(window.location.hash.slice(1)).get("resetPassword");
    if (reset !== null) {
      window.history.replaceState(null, "", window.location.pathname);
      setResetToken(reset);
      setScreen("password-recovery");
      setAuthRestoring(false);
      return;
    }
    const verificationToken = query.get("verifyEmail");
    if (verificationToken) {
      query.delete("verifyEmail");
      window.history.replaceState(null, "", `${window.location.pathname}${query.size ? `?${query}` : ""}${window.location.hash}`);
      setAuthVerificationToken(verificationToken);
      setScreen("verify-email");
      setAuthRestoring(false);
      return;
    }
    const restore = async () => {
      try {
        const response = await apiFetch(`${API_BASE_URL}/account/me`);
        if (!response.ok) {
          if (response.status !== 401) throw new Error("Could not restore your session. Please try logging in.");
          return;
        }
        const user = await response.json() as AccountResponse;
        if (cancelled) return;
        setCurrentUser(user);
        await daily.resumeRankedAttempt(() => cancelled);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not restore session.");
      } finally { if (!cancelled) setAuthRestoring(false); }
    };
    void restore();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!accountPanelOpen || !currentUser) return;
    setAccountHistory([]);
    setAccountHistoryHasMore(false);
    let cancelled = false;
    setAccountHistoryLoading(true);
    apiFetch(`${API_BASE_URL}/quiz/results?userId=${currentUser.id}&limit=10`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data: QuizHistoryResponse | null) => {
        if (cancelled || !data) return;
        setAccountHistory(data.results);
        setAccountHistoryHasMore(data.hasMore);
      })
      .catch(() => {})
      .finally(() => { if (!cancelled) setAccountHistoryLoading(false); });
    return () => { cancelled = true; };
  }, [accountPanelOpen, currentUser]);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (accountPanelRef.current && !accountPanelRef.current.contains(event.target as Node)) {
        setAccountPanelOpen(false);
      }
    };
    if (accountPanelOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [accountPanelOpen]);

  const loadMoreHistory = useCallback(async () => {
    if (!currentUser || accountHistoryLoading || accountHistory.length === 0) return;
    const before = accountHistory[accountHistory.length - 1].completedAtMillis;
    setAccountHistoryLoading(true);
    try {
      const response = await apiFetch(
        `${API_BASE_URL}/quiz/results?userId=${currentUser.id}&limit=10&before=${before}`
      );
      if (!response.ok) return;
      const data = (await response.json()) as QuizHistoryResponse;
      setAccountHistory((prev) => [...prev, ...data.results]);
      setAccountHistoryHasMore(data.hasMore);
    } catch {
      // silent
    } finally {
      setAccountHistoryLoading(false);
    }
  }, [currentUser, accountHistoryLoading, accountHistory]);

  const clearAuthFields = () => {
    setResetToken(null);
    setAuthEmail("");
    setAuthPassword("");
    setAuthNickname("");
    setAuthNotice(null);
    setError(null);
  };

  const finishSignIn = async (user: AccountResponse) => {
    setCurrentUser(user);
    clearAuthFields();
    if (returnToDaily) await daily.startDaily();
    else setScreen("home");
  };

  const login = async () => {
    setLoading(true); setError(null); setAuthNotice(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/account/login`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: authEmail, password: authPassword })
      });
      const payload = await response.json();
      if (!response.ok) {
        if (response.status === 403) { setAuthPendingEmail(authEmail); setAuthPassword(""); setScreen("verify-email"); }
        throw new Error(payload.message || "Login failed.");
      }
      const user = payload as AccountResponse;
      if (!user.emailVerified && !user.token) {
        setAuthPendingEmail(authEmail); setAuthPassword(""); setScreen("verify-email"); return;
      }
      await finishSignIn(user);
    } catch (err) { setError(err instanceof Error ? err.message : "Login failed."); }
    finally { setLoading(false); }
  };

  const register = async () => {
    setLoading(true); setError(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/account`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: authEmail, password: authPassword, nickname: authNickname })
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.message || "Registration failed.");
      const user = payload as AccountResponse;
      if (!user.emailVerified) { setAuthPendingEmail(authEmail); setAuthPassword(""); setScreen("verify-email"); return; }
      await finishSignIn(user);
    } catch (err) { setError(err instanceof Error ? err.message : "Registration failed."); }
    finally { setLoading(false); }
  };

  const confirmVerification = async () => {
    if (!authVerificationToken) return;
    setLoading(true); setError(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/account/verify-email`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: authVerificationToken, password: authVerifyPassword })
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.message || "Could not verify email.");
      setAuthVerificationToken(null); setAuthVerifyPassword("");
      await finishSignIn(payload as AccountResponse);
      setAuthNotice("Email verified. You're ready to play.");
    } catch (err) { setError(err instanceof Error ? err.message : "Could not verify email."); }
    finally { setLoading(false); }
  };

  const resendVerification = async () => {
    setLoading(true); setError(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/account/verification`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: authPendingEmail })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.message || "Could not resend verification email.");
      setAuthNotice(data.message);
    } catch (err) { setError(err instanceof Error ? err.message : "Could not resend verification email."); }
    finally { setLoading(false); }
  };

  const logout = async () => {
    setLoading(true); setError(null);
    try {
      const response = await apiFetch(`${API_BASE_URL}/account/logout`, { method: "POST" });
      if (!response.ok) throw new Error("Could not log out. Please try again.");
      daily.forgetRankedAttempt();
      setCurrentUser(null); setAccountPanelOpen(false); setAccountHistory([]); setAccountHistoryHasMore(false); setScreen("home");
    } catch (err) { setError(err instanceof Error ? err.message : "Could not log out."); }
    finally { setLoading(false); }
  };

  return {
    isAdmin, authEmail, setAuthEmail, authPassword, setAuthPassword, resetToken,
    setResetToken, authPendingEmail, setAuthPendingEmail, authVerificationToken,
    authVerifyPassword, setAuthVerifyPassword, authNotice, setAuthNotice, authNickname,
    setAuthNickname, accountPanelOpen, setAccountPanelOpen, accountHistory,
    accountHistoryLoading, accountHistoryHasMore, accountPanelRef, loadMoreHistory,
    clearAuthFields, login, register, confirmVerification, resendVerification, logout,
    formatDate,
  };
}

export type Account = ReturnType<typeof useAccount>;
