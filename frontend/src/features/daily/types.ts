import type { PlayerAccomplishments } from "../../DailyAccomplishments";
import type { DailyScore } from "../../DailyScores";

export type DailyHintSource = "REMOTE" | "LOCAL";

type DailyStat = { name: string; value: string };
type DailyStatLine = { label: string; stats: DailyStat[] };

export type DailyHint =
  | { type: "IMAGE"; url: string; source: DailyHintSource }
  | { type: "AUDIO"; url: string; source: DailyHintSource }
  | { type: "VIDEO"; url: string; source: DailyHintSource }
  | { type: "TEXT"; value: string; attribution?: string | null }
  | { type: "STAT_LINE"; statLine: DailyStatLine }
  | { type: "ACCOMPLISHMENTS"; accomplishments: PlayerAccomplishments };

export type DailyStartResponse = {
  sessionId: string;
  date: string;
  hints: DailyHint[];
  hintsRevealed: number;
  totalHints: number;
  estimatedScore: number;
  timePenaltyPerSecond: number;
  hintPenaltyMultiplier: number;
  ranked: boolean;
  completed: boolean;
  gaveUp: boolean;
  finalScore: number | null;
  submittedScore: DailyScore | null;
  elapsedSeconds: number;
};
