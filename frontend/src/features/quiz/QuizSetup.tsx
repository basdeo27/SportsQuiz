import type { AppState } from "../../useAppState";
import { MIN_QUESTIONS, MAX_QUESTIONS } from "./useQuizSetup";
import type { Quiz } from "./useQuiz";

const quizTypeOptions = [
  {
    value: "LOGO",
    label: "Logos",
    description: "Guess the team from its badge or crest."
  },
  {
    value: "FACE",
    label: "Faces",
    description: "Guess the player from a headshot. Easy and medium use all-stars only."
  }
] as const;
const difficultyOptions = [
  {
    value: "EASY",
    label: "Easy",
    description: "Typo-friendly. Most of the name is enough."
  },
  {
    value: "MEDIUM",
    label: "Medium",
    description: "Must match exactly one of the accepted names."
  },
  {
    value: "HARD",
    label: "Hard",
    description: "City + team name required, no shortcuts."
  }
] as const;


type Props = {
  app: AppState;
  quiz: Quiz;
  goHome: () => void;
};

export function QuizSetup({ app, quiz, goHome }: Props) {
  const {
    screen, setScreen, loading, error, setError,
  } = app;
  const {
    quizType, setQuizType, faceSeasons, faceYear, faceLeagues, faceQuizMode,
    numberOfQuestions, setNumberOfQuestions, availableLeaguesByType, selectedLeagues,
    setSelectedLeagues, faceTeamsLoading, selectedFaceTeamIds, teamSearch, setTeamSearch,
    difficulty, setDifficulty, faceQuestionLimit, toggleLeague, toggleFaceTeam,
    chooseFaceQuizMode, changeFaceYear, filteredFaceTeams,
  } = quiz.setup;
  const { startQuiz, quizTypeLabel } = quiz;

  return (
    <>
      {screen === "mode" && (
        <section className="card setup">
          <h2>Choose your quiz</h2>
          <p className="supporting">
            Start with the question style, then narrow down the leagues.
          </p>
          <div className="quiz-type-grid">
            {quizTypeOptions.map((option) => (
              <button
                key={option.value}
                type="button"
                className={`quiz-type-card ${
                  quizType === option.value ? "is-selected" : ""
                }`}
                onClick={() => {
                  setQuizType(option.value);
                  setSelectedLeagues(new Set(option.value === "FACE" ? faceLeagues : availableLeaguesByType.LOGO));
                  if (option.value === "FACE") {
                    setScreen("faceScope");
                  } else {
                    setScreen("setup");
                  }
                  setError(null);
                }}
              >
                <div className="quiz-type-card__title">{option.label}</div>
                <div className="quiz-type-card__description">
                  {option.description}
                </div>
              </button>
            ))}
          </div>
          <div className="setup__actions">
            <button className="ghost-button" onClick={goHome}>
              Back
            </button>
          </div>
        </section>
      )}

      {screen === "faceScope" && (
        <section className="card setup">
          <h2>Choose your face quiz</h2>
          <p className="supporting">
            Pick whether to quiz by league or narrow the faces down to one or more
            specific teams.
          </p>
          <div className="quiz-type-grid">
            <button
              type="button"
              className={`quiz-type-card ${
                faceQuizMode === "LEAGUE" ? "is-selected" : ""
              }`}
              onClick={() => chooseFaceQuizMode("LEAGUE")}
            >
              <div className="quiz-type-card__title">By League</div>
              <div className="quiz-type-card__description">
                Select one or more leagues. Easy and medium stay all-star only.
              </div>
            </button>
            <button
              type="button"
              className={`quiz-type-card ${
                faceQuizMode === "TEAM" ? "is-selected" : ""
              }`}
              onClick={() => chooseFaceQuizMode("TEAM")}
            >
              <div className="quiz-type-card__title">By Team</div>
              <div className="quiz-type-card__description">
                Select one or more teams. Any player from those teams can appear.
              </div>
            </button>
          </div>
          {error && <div className="message error">{error}</div>}
          <div className="setup__actions">
            <button className="ghost-button" onClick={() => setScreen("mode")}>
              Back
            </button>
          </div>
        </section>
      )}

      {screen === "setup" && (
        <section className="card setup">
          <h2>Build your {quizType === "LOGO" ? "logo" : "face"} quiz</h2>
          <p className="supporting">
            {quizType === "LOGO"
              ? "Pick the leagues, question count, and difficulty."
              : faceQuizMode === "TEAM"
                ? "Pick the teams, question count, and difficulty. Team face quizzes can include any player on the selected teams."
                : "Pick the leagues, question count, and difficulty. Easy and medium face quizzes are limited to all-stars."}
          </p>
          {quizType === "FACE" && (
            <div className="setup__row">
              <label htmlFor="faceYear">Roster year</label>
              <select id="faceYear" value={faceYear ?? ""} onChange={(event) => changeFaceYear(Number(event.target.value))} disabled={loading || faceSeasons.length === 0}>
                {faceYear === null && <option value="">Loading roster years…</option>}
                {faceSeasons.map((season) => <option key={season.year} value={season.year}>{season.year}</option>)}
              </select>
              <p className="supporting">For seasons spanning two years, choose the year the season starts.</p>
            </div>
          )}

          <div className="setup__row">
            <label htmlFor="questionCount">Number of questions</label>
            <div className="setup__count">
              <input
                id="questionCount"
                type="range"
                min={MIN_QUESTIONS}
                max={quizType === "FACE" && faceQuestionLimit > 0 ? faceQuestionLimit : MAX_QUESTIONS}
                value={numberOfQuestions}
                onChange={(event) =>
                  setNumberOfQuestions(Number(event.target.value))
                }
              />
              <span>{numberOfQuestions}</span>
            </div>
          </div>

          <div className="setup__row">
            {quizType === "FACE" && faceQuizMode === "TEAM" ? (
              <>
                <div className="setup__split">
                  <p>Select teams</p>
                  <span className="tag">
                    {selectedFaceTeamIds.size} selected
                  </span>
                </div>
                <input
                  className="setup__search"
                  type="text"
                  placeholder="Search teams or leagues..."
                  value={teamSearch}
                  onChange={(event) => setTeamSearch(event.target.value)}
                  disabled={loading}
                />
                <div className="team-grid">
                  {filteredFaceTeams.map((team) => (
                    <button
                      key={team.teamId}
                      type="button"
                      className={`team-card ${
                        selectedFaceTeamIds.has(team.teamId) ? "is-selected" : ""
                      }`}
                      onClick={() => toggleFaceTeam(team.teamId)}
                    >
                      <div className="team-card__title">{team.teamName}</div>
                      <div className="team-card__meta">
                        {team.league} · {team.playerCount} players
                      </div>
                    </button>
                  ))}
                </div>
                {!loading && !faceTeamsLoading && filteredFaceTeams.length === 0 && (
                  <div className="message error">
                    No teams match that search.
                  </div>
                )}
              </>
            ) : (
              <>
                <p>Select leagues</p>
                <div className="league-grid">
                  {(quizType === "FACE" ? faceLeagues : availableLeaguesByType.LOGO).map((league) => (
                    <label key={league} className="league-chip">
                      <input
                        type="checkbox"
                        checked={selectedLeagues.has(league)}
                        onChange={() => toggleLeague(league)}
                      />
                      <span>{league}</span>
                    </label>
                  ))}
                </div>
              </>
            )}
          </div>

          <div className="setup__row">
            <p>Choose difficulty</p>
            <div className="difficulty-grid">
              {difficultyOptions.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  className={`difficulty-card ${
                    difficulty === option.value ? "is-selected" : ""
                  }`}
                  onClick={() => setDifficulty(option.value)}
                >
                  <div className="difficulty-card__title">
                    {option.label}
                  </div>
                  <div className="difficulty-card__description">
                    {option.description}
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="setup__row">
            <p>Quiz type</p>
            <div className="quiz-type-inline">
              <span className="tag">{quizTypeLabel}</span>
              <button
                type="button"
                className="ghost-button"
                onClick={() =>
                  setScreen(quizType === "FACE" ? "faceScope" : "mode")
                }
              >
                Change
              </button>
            </div>
          </div>

          {quizType === "FACE" && !faceTeamsLoading && faceQuestionLimit === 0 && (
            <p className="supporting">Select a league or team with available players.</p>
          )}
          {error && <div className="message error">{error}</div>}

          <div className="setup__actions">
            <button
              className="ghost-button"
              onClick={() => setScreen(quizType === "FACE" ? "faceScope" : "mode")}
            >
              Back
            </button>
            <button
              className="primary-button"
              onClick={startQuiz}
              disabled={loading || (quizType === "FACE" && (faceTeamsLoading || faceQuestionLimit === 0))}
            >
              {loading ? "Starting..." : quizType === "FACE" && faceTeamsLoading ? "Loading players..." : "Start Quiz"}
            </button>
          </div>
        </section>
      )}
    </>
  );
}
