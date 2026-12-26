# Daily quiz research

Phase 1 is an opt-in job engine for editorial research. It uses synthetic
candidates in development and sourced hints in production. It never writes to the live daily pool or face quiz hints.

## Design for additional quiz formats

Keep **content type** separate from **topic**. An athlete hint and a standalone
question need different fields and review rules. Hockey and geography could
use the same standalone question format with different sources and prompts.
Only athlete hint generation exists today.

| Shared engine | Content-specific behavior |
|---|---|
| Scheduling, manual runs, retries, leases and spending limits | Subject selection, generation settings and prompts |
| Checkpoints, provenance and candidate IDs | Payload schema, fact checks and duplicate detection |
| Review queue, decisions, edits and history | Preview, editor, completion rules and export format |

For the next dashboard work, keep job controls and history reusable. Put
athlete counts, hints per athlete and player progress in the athlete form.
Use a shared review queue with a content-specific preview. A future sports
question could show a question, answer, explanation and sources together.
Approving it would accept one question. The five-hint completion rule belongs
only to athlete research. Keep feedback tagged by type and topic so preferences
for one format do not silently influence another.

## Current implementation

Each run and its summary carry a format with content type `athlete_hint`,
topic `nhl` and schema version `1`. Candidates inherit that format from
their enclosing run. Keep it with each candidate when exporting or moving
candidates into separate records. Older records without a format default to
NHL hints. Unknown formats fail before provider access.

| Component | Responsibility |
|---|---|
| Spring ResearchJobs and ResearchWorker | Schedule, claim, supervise, retry and save progress |
| Spring AthleteHints | Build worker input and validate candidate order, player ID and size |
| scripts/research/main.py | Read one job, choose a registered handler and stream JSON lines |
| scripts/research/provider.py | Call Anthropic and return text and search result URLs |
| scripts/research/athlete_hints.py | Build NHL prompts, check evidence URLs and resume per player |

The Python registry accepts a handler taking a job and an optional search
function. Offline handlers receive no search function. A question fixture
in `scripts/tests/test_daily_research.py` exercises routing without athletes.
Both Docker builds package all Python modules in this directory.

Before supporting a second content type end to end, move player selection,
settings, progress and candidate storage out of the shared Kotlin queue.
Keep existing API fields readable during migration. Scope daily deduplication
to each schedule and preserve the original format and settings on retry.

## Decisions and roadmap

1. Spring owns scheduling, authentication, job state and worker supervision.
   Python gets one job over stdin and returns one candidate per stdout line.
   This keeps database credentials out of the worker and centralizes ownership
   checks. Local files support development. DynamoDB coordinates replicas.
2. Build an admin dashboard for defaults, manual overrides, run progress,
   cancellation, retries and individual athlete requests. Add presets later.
3. Harden sourced Python research. Cache profiles,
   validate sources, check answer leaks and detect similar stories. Before
   enabling any paid provider, reserve estimated maximum costs atomically,
   reconcile actual usage and enforce a configurable daily cap across triggers.
4. Add editorial review. Candidates start unapproved. Distinguish ignored
   candidates from explicit rejections. Store edits, reason tags and comments.
   Remove athletes from all queues at five approvals, with manual reopening.
5. Add YouTube discovery, watch links, timestamp confidence, spoiler and
   rights notes. Keep discovery separate from media acquisition.
6. Send a daily review digest. Retrieve relevant positives, negatives and
   edits for the next prompt. Track originality, acceptance and cost per
   approved hint before considering a custom ranking model.
7. Export approved hints only through GitHub Actions to research/approved-hints
   and a standing PR. Keep publishing a separate human decision.

## Reliability model

A manual request has a stable client UUID. A scheduled request uses the local
calendar date. The queue is FIFO, with one owner across all replicas. A stalled
worker loses its lease. A successor resumes at the first missing candidate.
Ownership checks protect stored results, not exactly-once billing of a future
external service. Cancellation and retry preserve accepted checkpoints.

## Choosing the research provider

Spring selects the mode for every scheduled run, manual run and retry.
The API cannot override it. The default local profile, mixed profiles and
local storage all use synthetic hints. The child process receives no inherited
API keys. Running the Python script without arguments also uses mock data.

For production, set `SPRING_PROFILES_ACTIVE=prod` as the sole active profile,
`QUIZ_STORAGE=dynamo` and `QUIZ_RESEARCH_ENABLED=true`. Inject
`ANTHROPIC_API_KEY` into the backend runtime using the existing Anthropic secret. No separate
research key is required. Usage shares the same account and quota as the
other scripts. The local Spring worker strips this variable even if set.
Missing credentials fail the run. Both Docker images default to prod, so
set `SPRING_PROFILES_ACTIVE=local` and `QUIZ_STORAGE=local` for local containers.
Keep production credentials and tables separate from development.

Each unfinished player gets one Claude Sonnet 4.6 request with up to four
web searches per attempt. Each emitted hint links to a returned search URL.
Editors must still verify the claim. Insufficient valid results fail the run
and preserve earlier checkpoints. Retries can incur additional charges.
Leave paid runs disabled until spending controls in step 3 are in place.
The engine never publishes these hints automatically.

## Running Phase 1 locally

Run from the repository root with Java 21 and Python 3.10+ on PATH.
The feature is disabled unless explicitly enabled. No paid API keys, Python
packages, Docker or AWS services are required for the local path.

```sh
QUIZ_STORAGE=local QUIZ_RESEARCH_ENABLED=true ./gradlew bootRun
```

Use the local profile only on a development machine. Sign in as the seeded
local administrator. The API uses the same account allowlist as monitoring
(`QUIZ_MONITORING_ADMIN_IDS`). Never enable development credentials in production.
Cookie-authenticated writes require `X-CSRF-Protection: 1` and an allowed browser
origin. Use the existing frontend apiFetch helper or an admin bearer session.

From a terminal with an admin token in ADMIN_TOKEN, start a manual run and
check its status. Keep the same ID for retries of the POST. A new ID means a new run.

```sh
base=http://localhost:8080/v0/admin/research
auth="Authorization: Bearer $ADMIN_TOKEN"
request_id=$(python3 -c 'import uuid; print(uuid.uuid4())')
curl -fsS -H "$auth" -H 'Content-Type: application/json' \
  -d "{\"requestId\":\"$request_id\",\"athleteCount\":10,\"hintsPerAthlete\":8}" "$base/runs"
curl -fsS -H "$auth" "$base/runs/manual-$request_id"
```

| API path relative to /v0/admin/research | Behavior |
|---|---|
| GET /settings | Read persisted defaults |
| PUT /settings | Replace defaults. Omitted fields revert to initial values. |
| POST /runs | Required requestId UUID and optional athleteCount, hintsPerAthlete. Returns 202 with a summary. Replaying an ID returns the existing job. |
| GET /runs | Last 100 enqueued or retried runs with counts |
| GET /runs/{id} | Settings snapshot, athlete IDs, status, attempts and saved candidates |
| POST /runs/{id}/cancel | Cancel queued or running work. Finished runs stay unchanged. |
| POST /runs/{id}/retry | Requeue failed or cancelled work with remaining attempts. |

Example full settings body with the timer enabled:

```json
{"enabled":true,"time":"06:00","zone":"America/Toronto","athleteCount":10,"hintsPerAthlete":8}
```

The timer starts disabled. It checks once a minute and catches up after the
configured time on the same local day, including when first enabled. It does
not backfill prior days. Changing the time does not retrigger a completed slot.
Manual runs ignore the timer switch. Each job snapshots 1–50 athletes and 1–10
candidates each. The player pool rotates through the 2026 NHL face roster.
It is temporary and independent of the daily master athlete list. All output
is test-only, has zero AI spend and has no route to publication.

## Operations and storage

The worker polls every five seconds. The queue holds at most 100 runs.
Each attempt gets a fresh UUID token, 30-second heartbeats, a five-minute lease
and a one-hour deadline. Cancelling invalidates ownership immediately. A blocked
child is killed on the next watchdog check. Abandoned jobs can be reclaimed
up to three attempts total. Explicit process failures require a manual retry.
A failed write or a restart can replay uncommitted work. The worker gets a
fixed executable and script path, minimal environment, a JSON input document
and a zero-based resume offset. Kotlin validates athlete, sequence and size,
then persists each full candidate before advancing. Worker stderr goes to logs.

Local mode uses an atomic file replacement under `.research/` and a process
lock. Configure `QUIZ_RESEARCH_DIRECTORY` for an alternate local directory.
Local snapshots rewrite all history, appropriate for development only.
Use `QUIZ_RESEARCH_PYTHON` and `QUIZ_RESEARCH_WORKER` to override paths on
the server. Both container build paths include Python and the worker.

With `QUIZ_STORAGE=dynamo`, enabling the feature uses the existing DynamoTables
startup helper with `QUIZ_RESEARCH_TABLE` (default `sports-quiz-research`).
It needs table and TTL setup permissions plus strongly consistent reads and
transactional puts. Confirm production IAM before enabling. All replicas
must share the same regional table. The CONTROL item holds queue, recent IDs,
cursor, settings and lease. Each RUN# item holds one job and its checkpoints.
Every mutation compares the control revision and writes both records in one
transaction. No process-local mutex is relied on between replicas. The active
queue head is the global execution lock. No separate athlete lock is needed
while there is one active run. Before adding parallelism, add athlete-level
claims and verify cancellation and budget enforcement across workers.

The current engine uses full-record writes and retains run IDs for deduplication.
Do not store video, transcripts or long research payloads inline. Split paid
generation into per-candidate records before scaling up. No retention policy,
feedback database, real budget ledger, email, dashboard or
branch export is active in this phase.

## Checks

```sh
./gradlew test --tests '*ResearchJobsTest' --tests '*ResearchApiTest'
python3 -m unittest discover -s scripts/tests -p test_release.py
```

The job tests use independent repository instances, simulated time and a real
Python subprocess. The API test uses local sessions and a temporary directory.
Before production rollout, run competing replicas against a disposable DynamoDB
table and smoke-test the release container with the feature enabled.

To include the opt-in cross-replica test, point DYNAMODB_TEST_ENDPOINT at a
running **local** DynamoDB emulator. The test creates and deletes a uniquely
named table. Without a localhost endpoint the integration test is skipped.

```sh
DYNAMODB_TEST_ENDPOINT=http://localhost:8000 ./gradlew test --tests '*ResearchDynamoTest'
```
