export type League = "NBA" | "MLB" | "NFL" | "NHL" | "EPL";
export type QuizType = "LOGO" | "FACE";
export type QuizDifficulty = "EASY" | "MEDIUM" | "HARD";
export type FaceQuizMode = "LEAGUE" | "TEAM";

export type QuizQuestion = {
  id: string;
  league: League;
  logoUrl: string;
  fullName: string;
  hints?: Partial<Record<QuizDifficulty, string[]>> | null;
};

export type QuizResponse = {
  quizId: string;
  questions: QuizQuestion[];
  year: number | null;
};

export type FaceSeasonOption = {
  year: number;
  leagues: League[];
};

export type FaceTeamOption = {
  teamId: string;
  teamName: string;
  league: League;
  playerCount: number;
  allStarCount: number;
};

export type QuizReviewQuestion = {
  id: string;
  league: League;
  logoUrl: string;
  fullName: string;
  submittedAnswer: string | null;
  correct: boolean | null;
  skipped: boolean | null;
  hinted: boolean;
};

export type QuizReviewResponse = {
  quizId: string;
  difficulty: string;
  questions: QuizReviewQuestion[];
  totalQuestions: number;
  correctCount: number;
  incorrectCount: number;
  skippedCount: number;
  elapsedSeconds: number;
  score: number;
};
