import { useState } from "react";

type Screen =
  | "home"
  | "login"
  | "register"
  | "verify-email"
  | "password-recovery"
  | "account"
  | "mode"
  | "faceScope"
  | "setup"
  | "quiz"
  | "complete"
  | "review"
  | "daily"
  | "daily-leaderboard"
  | "daily-done";

export type AccountResponse = {
  id: string;
  username: string;
  email: string | null;
  emailVerified: boolean;
  nickname: string;
  createdAtMillis: number;
  token?: string;
};

export function useAppState() {
  const [screen, setScreen] = useState<Screen>("home");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [currentUser, setCurrentUser] = useState<AccountResponse | null>(null);
  const [authRestoring, setAuthRestoring] = useState(true);
  const [returnToDaily, setReturnToDaily] = useState(false);

  return {
    screen, setScreen, loading, setLoading, error, setError, currentUser, setCurrentUser,
    authRestoring, setAuthRestoring, returnToDaily, setReturnToDaily,
  };
}

export type AppState = ReturnType<typeof useAppState>;
