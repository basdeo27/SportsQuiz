import { apiFetch, API_BASE_URL } from "../../api";
import type { AppState } from "../../useAppState";
import { useEffect, useMemo, useState } from "react";
import type { League, QuizType, QuizDifficulty, FaceQuizMode, FaceSeasonOption, FaceTeamOption } from "./types";

export const MIN_QUESTIONS = 1;
export const MAX_QUESTIONS = 25;

export function useQuizSetup({ screen, setScreen, setError }: AppState) {
  const [quizType, setQuizType] = useState<QuizType>("LOGO");
  const [faceSeasons, setFaceSeasons] = useState<FaceSeasonOption[]>([]);
  const [faceYear, setFaceYear] = useState<number | null>(null);
  const selectedFaceSeason = faceSeasons.find((season) => season.year === faceYear);
  const faceLeagues = selectedFaceSeason?.leagues ?? [];
  const [faceQuizMode, setFaceQuizMode] = useState<FaceQuizMode>("LEAGUE");
  const [numberOfQuestions, setNumberOfQuestions] = useState(10);
  const [availableLeaguesByType, setAvailableLeaguesByType] = useState<Record<QuizType, League[]>>({ LOGO: [], FACE: [] });
  const [selectedLeagues, setSelectedLeagues] = useState<Set<League>>(new Set());
  const [faceTeamsLoading, setFaceTeamsLoading] = useState(false);
  const [faceTeamOptions, setFaceTeamOptions] = useState<FaceTeamOption[]>([]);
  const [selectedFaceTeamIds, setSelectedFaceTeamIds] = useState<Set<string>>(
    new Set()
  );
  const [teamSearch, setTeamSearch] = useState("");
  const [difficulty, setDifficulty] = useState<QuizDifficulty>("EASY");
  const faceQuestionLimit = Math.min(MAX_QUESTIONS, faceTeamOptions
    .filter((team) => faceQuizMode === "TEAM" ? selectedFaceTeamIds.has(team.teamId) : selectedLeagues.has(team.league))
    .reduce((count, team) => count + (faceQuizMode === "TEAM" || difficulty === "HARD" ? team.playerCount : team.allStarCount), 0));
  useEffect(() => {
    if (quizType === "FACE" && faceQuestionLimit > 0) {
      setNumberOfQuestions((count) => Math.min(count, faceQuestionLimit));
    }
  }, [quizType, faceQuestionLimit]);

  useEffect(() => {
    let cancelled = false;
    apiFetch(`${API_BASE_URL}/quiz/face-seasons`)
      .then((r) => { if (!r.ok) throw new Error("Could not load roster years."); return r.json(); })
      .then((seasons: FaceSeasonOption[]) => {
        if (cancelled) return;
        setFaceSeasons(seasons);
        const years = seasons.map((season) => season.year);
        const currentYear = new Date().getFullYear();
        setFaceYear(years.includes(currentYear) ? currentYear : years.length ? Math.max(...years) : null);
      })
      .catch((err) => { if (!cancelled) setError(err.message); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (quizType !== "FACE" || (screen !== "setup" && screen !== "faceScope") || faceYear === null) return;
    let cancelled = false;
    setFaceTeamOptions([]);
    setSelectedFaceTeamIds(new Set());
    setFaceTeamsLoading(true);
    apiFetch(`${API_BASE_URL}/quiz/teams?year=${faceYear}`)
      .then((r) => { if (!r.ok) throw new Error("Could not load teams for this year."); return r.json(); })
      .then((teams: FaceTeamOption[]) => { if (!cancelled) setFaceTeamOptions(teams); })
      .catch((err) => { if (!cancelled) setError(err.message); })
      .finally(() => { if (!cancelled) setFaceTeamsLoading(false); });
    return () => { cancelled = true; };
  }, [quizType, faceYear, screen === "setup" || screen === "faceScope"]);

  useEffect(() => {
    apiFetch(`${API_BASE_URL}/quiz/leagues`)
      .then((r) => r.json())
      .then((data: Record<QuizType, League[]>) => {
        setAvailableLeaguesByType(data);
        setSelectedLeagues(new Set(data.LOGO));
      });
  }, []);

  const resetSetup = () => {
    setDifficulty("EASY");
    setQuizType("LOGO");
    setFaceQuizMode("LEAGUE");
    setSelectedLeagues(new Set(availableLeaguesByType.LOGO));
    setSelectedFaceTeamIds(new Set());
    setTeamSearch("");
  };

  const toggleLeague = (league: League) => {
    setSelectedLeagues((prev) => {
      const next = new Set(prev);
      if (next.has(league)) {
        next.delete(league);
      } else {
        next.add(league);
      }
      return next;
    });
  };

  const toggleFaceTeam = (teamId: string) => {
    setSelectedFaceTeamIds((prev) => {
      const next = new Set(prev);
      if (next.has(teamId)) {
        next.delete(teamId);
      } else {
        next.add(teamId);
      }
      return next;
    });
  };

  const chooseFaceQuizMode = (mode: FaceQuizMode) => {
    setFaceQuizMode(mode);
    setError(null);
    setScreen("setup");
  };

  const changeFaceYear = (year: number) => {
    setFaceYear(year);
    setNumberOfQuestions((count) => Math.min(count, 5));
    setSelectedLeagues(new Set(faceSeasons.find((season) => season.year === year)?.leagues ?? []));
    setSelectedFaceTeamIds(new Set());
    setFaceTeamOptions([]);
    setTeamSearch("");
    setError(null);
  };

  const filteredFaceTeams = useMemo(() => {
    const query = teamSearch.trim().toLowerCase();
    if (!query) {
      return faceTeamOptions;
    }
    return faceTeamOptions.filter((team) => {
      return (
        team.teamName.toLowerCase().includes(query) ||
        team.league.toLowerCase().includes(query)
      );
    });
  }, [faceTeamOptions, teamSearch]);

  return {
    quizType, setQuizType, faceSeasons, faceYear, faceLeagues, faceQuizMode,
    numberOfQuestions, setNumberOfQuestions, availableLeaguesByType, selectedLeagues,
    setSelectedLeagues, faceTeamsLoading, selectedFaceTeamIds, teamSearch, setTeamSearch,
    difficulty, setDifficulty, faceQuestionLimit, filteredFaceTeams, faceTeamOptions,
    toggleLeague, toggleFaceTeam, chooseFaceQuizMode, changeFaceYear, resetSetup,
  };
}
