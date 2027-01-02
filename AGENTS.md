# Sports Quiz

## Work efficiently

- Check `git status --short` and preserve unrelated edits. Pick the relevant row below. Read only needed sections, including [engineering conventions](.agent/README.md) when applicable.
- Locate symbols with `rg -n -M 180` scoped to likely paths. Read surrounding lines. Widen searches for callers or missing context. Reuse findings until files change.
- For datasets and generated files, start with filenames, counts or selected fields. Avoid dumping JSON, research notes, logs or whole diffs.
- Keep updates to new findings and decisions. Update the relevant guide once when behavior changes. For handoffs, record changed paths, verification and remaining work.

## Find the code

Kotlin root `src/main/kotlin/com/elliotmoose/Sports/Quiz/`. Tests mirror packages in `src/test/kotlin/`. React in `frontend/src/` uses `App.tsx` for navigation, `api.ts` for HTTP and `features/{quiz,daily,account}/` for screens and hooks.

| Area | Entry points | Guide |
| --- | --- | --- |
| Logo and face quizzes | `quiz/`, `QuizImage.tsx`, `src/main/resources/data/` | [Rosters](docs/face-rosters.md) |
| Athlete of the Day | `daily/`, `DailyPlay.tsx`, `DailyScores.tsx` | [Scoring and persistence](.agent/daily-leaderboard.md), [hints](docs/daily-hints.md) |
| Accounts and admin | `account/`, `config/`, `AdminAccess.tsx`, `Admin.tsx` | [Production readiness](docs/production-readiness.md) |
| Research and review | `research/`, `scripts/research/`, `Research.tsx` | [Research design](docs/daily-research.md#design-for-additional-quiz-formats) |
| Deployment | `.github/workflows/`, `scripts/release.py`, `src/main/resources/application*.yaml` | [Deployment](docs/deployment.md) |

Keep athlete logic in format handlers and scheduling, storage and review generic. Mock research locally. Preserve spending checks. Never print credentials.

## Run and verify

From root, run `make dev-backend` and `cd frontend && npm run dev` in separate terminals.

Run focused tests first. Expand for shared or cross-layer changes. Capture verbose logs once, preserve exit status and inspect failure excerpts before rerunning.

- Kotlin — `./gradlew test --tests '*DailyAttemptServiceTest'`
- Python — `python3 -m unittest scripts.tests.test_daily_research`
- React — `cd frontend && node --test tests/Research.test.mjs`
- Frontend — `cd frontend && npm test && npm run build` (includes daily media)

Review changed hunks and new files. Run `git diff --check`. Summarize results and verification gaps.
