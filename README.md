# Sports Quiz App

The quiz is live at [funsportsquiz.com](https://funsportsquiz.com).

See the [agent ticket dispatcher guide](docs/agent-queue.md) for the offline demo and GitHub setup.

## Backend (Spring Boot)

From the repo root:

```bash
make db-up
./gradlew bootRun
```

The API will be available at `http://localhost:8080`. The default profile is
`local`: scores and accounts use DynamoDB Local at `http://localhost:8000`
with placeholder credentials. No AWS credentials are needed. IntelliJ's plain
`bootRun` configuration uses the same defaults.

For development with in-memory storage (no database required):

```bash
QUIZ_STORAGE=local ./gradlew bootRun --args='--spring.profiles.active=local'
```

The `local` and `dev` profiles create a default account with username `user`
and password `user`. Its password is restored on each startup, while its ID
and existing results are preserved. This account is never seeded when the
`prod` profile is active. Normal account registration still requires at least
eight characters in a password. Email verification is disabled in development;
`user` / `user` works without a mail service. `user@localhost.test` / `user`
also works.

## Frontend (React + Vite)

From the repo root:

```bash
cd frontend
npm install
npm run dev
```

Vite runs at `http://localhost:5173` and proxies `/v0` requests to the backend at `http://localhost:8080`.

### Frontend structure

In `frontend/src/`, `App.tsx` connects the header, home page and feature screens.
Keep the hooks mounted across screen changes so that navigating between setup,
play and review preserves the current session. `useAppState.ts` holds shared
navigation, identity, loading and error state.

- `features/quiz/` handles logo and face quizzes. Edit `useQuizSetup.ts` for roster selection and question limits, and `useQuiz.ts` for gameplay and review.
- `features/daily/` handles availability, timers, ranked session restoration and daily results.
- `features/account/` handles sign-in, verification, access checks and history.
- `main.tsx` loads `Admin.tsx` separately for `/admin`. Research controls live in `Research.tsx` and performance reports in `features/research/`.

Run `npm test` in `frontend/` for component and integration checks. The app tests
use server rendering and mocked API responses.

### Frontend API base URL

The frontend uses `/v0` through the local Vite proxy. Production also uses
relative `/v0` URLs: the deployment workflow configures CloudFront to route
API calls to the backend, keeping secure login cookies on the frontend domain.
The GitHub `VITE_API_BASE_URL` secret is used as that backend origin, not as a
browser API URL. Backend daily media is routed under `/assets/daily/*`.

## Audio hint preparation

Run `make audio-setup` once, then:

```bash
make audio-clip URL="https://www.youtube.com/watch?v=VIDEO_ID" START="1:24" END="1:38" PLAYER="brady"
```

Creates an MP3, caches the download and prints its hint JSON reference. Local
MOV/video files work with `INPUT="/path/to/recording.mov"` instead of `URL`.
See [setup, options and media publishing](docs/audio-clips.md).

## Local NoSQL (DynamoDB Local)

Requires Docker. From the repo root:

```bash
make db-up
```

Stop it with:

```bash
make db-down
```

Start the backend against DynamoDB Local:

```bash
./gradlew bootRun --args='--spring.profiles.active=local'
```

Alternatively, `make dev-backend` starts both DynamoDB Local and the backend.
Questions continue to load from local JSON. Production containers explicitly
set `SPRING_PROFILES_ACTIVE=prod` to use AWS DynamoDB. Outside Docker, select
production explicitly with `--args='--spring.profiles.active=prod'`.

## Daily leaderboard and history

Public standings are off by default. Set `QUIZ_DAILY_LEADERBOARD_ENABLED=true`
and restart the backend to enable them. The frontend checks `/v0/daily/features`
on page load. While disabled, `/v0/daily/leaderboard` returns 404. Signed-in
attempts still save to personal history and can appear in standings if re-enabled.

Production serves one shared random athlete per London calendar day. The home
card disables play after a correct answer or giving up. Signed-in players use
account history. Guests use an HTTP-only browser cookie and play unranked.
Clearing that cookie allows another guest attempt. Sign in before starting to
join the leaderboard. Local development retains the practice picker.
See [daily authoring](docs/daily-hints.md#daily-selection) for details.

To require login for today's challenge, set `DAILY_LOGIN_REQUIRED=true`
(Spring property `quiz.daily.attempts.login-required`). The default is `false`.
Restart the backend after changing it; the frontend follows the server response
without a separate frontend flag or rebuild. For automated production releases,
set the `DAILY_LOGIN_REQUIRED` GitHub repository/environment variable and deploy.

The DynamoDB `sports-quiz-daily-scores` table supports direct user/date lookups
and paged user history. Its `daily-ranking` index serves the daily leaderboard
without scanning history. The index is maintained by DynamoDB and may briefly
lag behind a submission. Missing tables are created on startup; the backend's
IAM role needs access to this table and its index.

Set `DAILY_LEADERBOARD_PAGE_SIZE` to change the default batch size (50).
`quiz.daily.leaderboard.max-page-size` sets the request limit (100 by default).
Frontend leaderboard and history requests use the backend default. Both return
a cursor for loading the next page.

Production uses email + password login and verified email addresses. Signup
sends a single-use verification link through AWS SES; the user confirms their
password to activate the account. Existing username accounts can link an email
without losing their ID or scores. Browser login uses HttpOnly cookies and
Dynamo-backed sessions, surviving refreshes and backend restarts. Password
changes revoke existing sessions.

### Website and email branding

Edit [theme.json](src/main/resources/branding/theme.json) to change the shared
wordmark, palette, fonts, and card and button styles. Vite reads this file
for the website. The backend packages the same values with
[account-email.html](src/main/resources/branding/account-email.html) and
inlines them into new verification and password reset messages. Keep values
email-safe, using literal colors, sizes and font stacks with system fallbacks.
Run a full release after theme changes so both builds pick them up.

Website-only layout changes do not rewrite email markup. For structural
changes edit the email template too. Use
`./gradlew test --tests '*AccountEmailsTest' --rerun-tasks` to render
sample HTML in `build/reports/email-preview/` without sending mail.
The test fixtures use example links and sample expiration times.

### Forgotten passwords

Select **Forgot password?** on the login screen. The app accepts an account
email and queues a reset message through the configured mail sender. Accounts
without a linked email need the existing username migration flow.

- `POST /v0/account/forgot-password` takes `email` and returns the same 202
  response for valid addresses regardless of account existence. Delivery is
  limited to one attempt per account per minute. The work queue is in memory,
  so a restart or delivery error can require a new request.
- The email link uses a URL fragment that the browser clears on load. Reopen
  the message if the page is refreshed. Links expire after 30 minutes.
- `POST /v0/account/reset-password` takes `token` and `password`. Success
  verifies the linked mailbox, changes the password, invalidates existing
  sessions and outstanding reset links, and returns 204. Log in again.
- Local mail stays in memory. Run `./gradlew test --tests '*PasswordRecoveryTest'`
  to exercise recovery with the local inbox. Production uses the existing SES
  sender, frontend URL, account table and authentication session table.

### Private dashboard

Sign in on the quiz homepage, then open `/admin`. With the local Spring profile,
use `admin@localhost.test` / `admin`. The `user` / `user` login remains a regular player. Production has
no default administrators. To grant access, set the GitHub Actions repository
variable `QUIZ_MONITORING_ADMIN_IDS` to comma-separated account IDs from the
signed-in accounts' `GET /v0/account/me` responses and deploy the backend.
Remove an ID and redeploy to revoke access. An empty variable closes access.
Only the app shell is public. The dashboard API requires a valid session and
checks the allowlist on every read. Never put the monitoring key in frontend code.

The application role needs `dynamodb:BatchGetItem` on the monitoring table
in addition to its existing read and write permissions. The dashboard uses
`/v0/monitoring/dashboard?range=7d` with 24h, 7d or 30d windows including
the current partial period. Daily completion totals reuse existing data.
Scores, leagues, difficulty, hourly counts and traffic start on rollout.
The production check strip separately reads the latest 60 completed runs
from the public GitHub Actions API and may be unavailable or rate limited.

Traffic counts app loads outside the admin route. Browser storage holds only
the last visit date for this metric. The visit endpoint accepts a category,
so counts are estimates and can be affected by cleared storage or bots.
The API performance table separates requests to `/v0/admin/research` and its
subpaths from other consumer API requests. The latter still include automated
probes. Monitoring, OPTIONS and outbound AI calls are excluded. Select an API
metric in Activity to switch the chart between consumer and research traffic.

Mean, P50 (median), P95 and P99 measure server processing time in milliseconds.
Percentiles use nearest ranks across merged request histograms for the selected
window. Values are upper bounds, with millisecond precision through 20 ms and
roughly 12.5% steps up to two minutes, then wider intervals. No samples means
no timing value. Pre-rollout requests are unclassified and excluded from the
split. The original combined counts remain available to older API clients.
Traffic and timing counters flush every
30 seconds and can be lost on abrupt shutdown or failed writes.

### Monitoring API

Basic monitoring records endpoint errors and quiz completions. In local/dev:

```bash
curl -H 'X-Monitoring-Key: dev-monitoring' http://localhost:8080/v0/monitoring
```

Production requires a `MONITORING_API_KEY` secret of at least 32 characters.
The summary reports persistent totals and daily counts by quiz type, plus
endpoint error counts by HTTP status. Tracking starts with this release.

See [.agent/daily-leaderboard.md](.agent/daily-leaderboard.md) for the API/schema,
and [production rollout notes](docs/production-readiness.md) for SES setup,
required permissions, verification and rollback. These changes do not deploy
or configure live AWS resources automatically.

## Docker

Build the image (linux/amd64):

```bash
docker build --platform=linux/amd64 -t sports-quiz-backend .
```

Or use the helper script:

```bash
./scripts/build_docker.sh [tag]
```

Run locally:

```bash
docker run --rm -p 8080:8080 sports-quiz-backend
```

## Automatic deployments

PRs targeting main run backend tests and build both apps. Merging to main
then publishes an immutable commit-tagged ECR image and deploys the backend
and matching frontend automatically. Releases have saved artifacts, smoke
checks, failure rollback and a manual rollback action.

One-time OIDC, ECR/Lightsail and GitHub configuration is described in
[deployment setup](docs/deployment.md). Infrastructure setup runs separately;
no live deployment is performed by changing these files locally.

## Manual ECR push script

```bash
./scripts/push_ecr.sh <aws_account_id> <aws_region> <ecr_repo_name> [image_tag]
```

## S3 frontend push script

```bash
./scripts/push_s3_frontend.sh <aws_region> <s3_bucket> <cloudfront_distribution_id> [api_base_url]
```


We got our images from espn: https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/teams

Face quiz roster years and the 2026 collection workflow are documented in [docs/face-rosters.md](docs/face-rosters.md).

See [Daily quiz research](docs/daily-research.md) for the mock job engine, admin API and roadmap.
