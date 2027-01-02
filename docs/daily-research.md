# Daily quiz research

Phase 1 is an opt-in job engine for editorial research. It uses synthetic
candidates in development and sourced hints in production. It never writes to the live daily pool or face quiz hints.

## Local NBA evidence collection

Run from the repository root with Python 3.10+ and an IANA time zone database.
This command has no model, credentials, scheduler or publishing step. Use ESPN
NBA IDs, not the benchmark document’s identifiers or NBA.com IDs.

```sh
python3 -B -m scripts.research.nba --espn-id 1966 --season 2024
python3 -B -m scripts.research.nba --espn-id 1035 --name "Michael Jordan" --season 1998
python3 -B -m scripts.research.nba --espn-id 1966 --season 2024 --offline
```

The season argument is the **ending year**. The first command requests the
2023–24 game log and regular-season rows through 2023–24. Roster names come
from the local 2026 NBA face data. For retired players outside the roster,
supply the expected ESPN name. The collector checks both ID and name before
requesting statistics. Wikidata must match the same [ESPN identifier](https://www.wikidata.org/wiki/Property:P3685).

- Output lives in `.research/nba/<id>-<year>.json`. Use `--directory` for
  another location. Look up a record’s source key in `sources` to find its URL,
  UTC retrieval time and SHA-256 snapshot filename under `cache/`. Cached
  inputs are reused until `--refresh`. Offline mode never makes requests.
- An identity error aborts collection. Missing sources or failed comparisons
  produce a nonzero exit and a separate `.partial.json` with issues. Check the
  current command’s exit status and printed path. Older snapshots may coexist.
- Compare regular games played and one-decimal points, rebounds and assists
  per game against ESPN averages. This checks internal consistency within
  one provider. The [NBA tournament rules](https://cdn.nba.com/teams/uploads/sites/1610612744/2023/12/2324-gsw-media-guide.pdf#page=8)
  exclude the championship from regular-season statistics. All-Star games,
  the play-in and playoffs also stay separate. Dates use Eastern time.
- The NBA timeline uses season rows with appearances. Separate Wikidata
  claims may include other sports, duplicate or non-playing memberships,
  non-basketball honours and undated jerseys. `matchesNbaTeamName` is a
  normalized label match only. Dated statements use the selected calendar
  year as an upper bound, not an exact summer cutoff. Verify dates, team
  associations and award scope before turning these into hints.
- The ESPN endpoints are unofficial and may change. Use these as local
  research inputs. Check provider terms and reuse rights before scaling or
  distributing data. Raw caches and collected records stay out of Git.

Run `python3 -B -m unittest scripts.tests.test_nba_collectors` for offline tests.

### NBA benchmark dossiers

Run `python3 -B -m scripts.research.nba.benchmark` from the repository root.
Append `--offline` to use only saved responses. The collector reads the twenty
athlete IDs, names, featured seasons and game dates from the NBA research
bank. It checks the mapped ESPN ID against each profile. The ending year
for season rows is 2024. The game log is for the season containing the
example game, which can differ from the example season.

Open `.research/nba/first-20/report.md` for the comparison and links to
individual evidence files. The machine-readable summary is `summary.json`.
The output is local and independent of the live AI queue. Numeric comparisons
use the benchmark only after extraction. They do not certify narrative text,
venue, every career award or historical jersey dates. A matching game does
not guarantee a complete season log.

The [historical season archive](https://github.com/sumitrodatta/bball-reference-datasets)
supplies Larry Bird’s season averages from a pinned CSV revision. Separate
manual game records in `scripts/research/nba/historical-games.csv` supply
four independently sourced games absent from ESPN. These never enter the
automated counts. Review field-level differences and issues before using
the records. Zero game rows means the log was unavailable. The batch exits
nonzero for missing benchmark evidence, numeric mismatches or lookup failures.
Regular-log completeness warnings are reported separately.

### NHL deterministic benchmark

Run `python3 -B -m scripts.research.nhl` from the repository root. It caches
public NHL search, landing, game log and box score records and the men's Olympic
medal table. Add `--offline` to reuse the cache. Run
`node frontend/scripts/preview-nba.mjs --nhl` with frontend dependencies installed
and open `.research/nhl/deterministic/preview.html`.

The first 20 names, seasons and game dates come from the
[NHL reference bank](../src/main/resources/research/nhl-athlete-hint-ideas-first-20.md).
The benchmark checks numeric stat lines against independent NHL data through
June 2024. The April–June games in this sample are playoff games. The two
Olympic examples get clearly labelled NHL alternatives from the corresponding
regular season, ranked by points, goals and then date. The NHL feed cannot
verify those Olympic performances. Read `.research/nhl/first-20/report.md`
for coverage and the adjacent dossiers for evidence and source hashes.

League IDs are NHL player IDs. A jersey number is tied to the selected box
score. Timelines group regular-season appearances. Honours include selected
NHL awards and Olympic roster medals from 1992 through the cutoff, matched
by normalised full name for this cohort. They omit other international
competitions. Check the underlying records before publication. The shared
cache, name checks, season formatting, timeline and export modules also serve
the NBA benchmark. Neither benchmark writes to the production queue.

### NHL story and image pilot

After the NHL benchmark, run `python3 -B -m scripts.research.nhl.creative --collect-only`
to cache the five linked biographies. Each player's first five rows in
`scripts/research/nhl/topics.tsv` are story facts and the next five are image
connections. The summaries and anchors are manually curated. Check the passage
in context before adding a new topic. Only the summaries go to the models.

Run `python3 -B -m scripts.research.nhl.creative --ollama` for Qwen3 8B.
For an authorised paid run, use `--cap-cents 25` instead with the Anthropic
key in the process environment. This uses a separate NHL ledger under
`.research/nhl/creative/` and the existing paid reservation checks. Keep the ledger
in place across restarts. Run without arguments to rebuild `comparison.html`
there from saved replies. The review distinguishes five-word overlap with the
prompt from overlap with the biography. Flags are screening aids. Confirm facts,
quantities and spoiler safety manually. Image briefs are unproduced concepts.

### Deterministic NBA drafts

After building the first 20 dossiers, run these commands from the repository root.

```sh
python3 -B -m scripts.research.nba.honours
python3 -B -m scripts.research.nba.generate
```

The first command caches pinned award and selection tables. Add `--offline` for repeat runs.
It matches player identifiers against the cached Wikidata snapshot and counts award winners,
All-Star selections and All-NBA selections through 2023–24. The list covers selected individual honours.

Generation runs offline without AI or writes to the production queue. Open
`.research/nba/deterministic/review.md` for editorial review or inspect the adjacent
`drafts.json` for evidence, source references and skipped categories. Only the quoted
clues are player-facing. Difficulty estimates need review.

Run `node frontend/scripts/preview-nba.mjs` with frontend dependencies installed,
then open `.research/nba/deterministic/preview.html`. The local review uses the
daily React components and theme. Expand a player and use the notes under each
card to check its sources. Rebuild the preview after changing the drafts or UI.

The adjacent `daily-hints.json` groups daily hint arrays by benchmark ID. Each
entry corresponds to a candidate's `dailyHint` in `drafts.json`. Keep the legacy
`text` field for reproducible AI comparisons. Season averages and game totals use
`STAT_LINE`. The honours board uses `ACCOMPLISHMENTS`. Jerseys and timelines use
`TEXT` with numbers, teams and season spans retained separately in the evidence.
Review the cards before selecting them for a challenge.

Two manually curated files supplement the original award tables for these 20
players through summer 2024. `historical-finals.csv` records selected recipients
by ESPN ID from [NBA championships](https://www.nba.com/news/history-nba-champions)
and [Finals MVPs](https://www.nba.com/news/history-finals-mvp-winners). Championship
records must match a played team season. A team match alone never awards a title.
`historical-olympics.csv` records [basketball medallists](https://en.wikipedia.org/wiki/List_of_Olympic_medalists_in_basketball)
by edition and medal colour. Extend these files when expanding coverage. Missing
records are omitted and do not establish zero titles or medals.

Season averages and single games rank by points + 1.2 × rebounds + 1.5 × assists.
Team seasons require 40 appearances. Games come from the available sample for one season
and may include playoffs or play-ins. Limited logs cannot establish career records.
Timelines group consecutive seasons played. Jersey numbers require a team match, and
team dates alone cannot establish when a number was worn. Manual game and jersey records
are labelled separately. Missing evidence or possible spoilers can leave gaps.

Run `python3 -B -m unittest scripts.tests.test_nba_hints` for the offline generator tests.

### AI editing comparison

To rebuild the side-by-side report from the saved Qwen3 8B and Sonnet 4.6
responses, run `python3 -B -m scripts.research.nba.compare` followed by
`node frontend/scripts/preview-nba.mjs --compare`. Open
`.research/nba/refined/sonnet-vs-qwen.html`. These commands work offline and
require matching response caches. The report shows the original model inputs
and edits alongside the current cards, which can include newer honours.

After generating deterministic drafts, run `python3 -B -m scripts.research.nba.refine`.
This writes one prompt per athlete to `.research/nba/refined/requests.json` offline.
Prompts contain clue IDs and labelled facts without the answer field, reviewer notes or URLs.

- To use Ollama, append `--ollama MODEL:TAG` with the exact installed local tag.
  The editor calls loopback, records reported token counts and saves each response
  under a model-specific directory. Repeat the command to resume after a failure.
- To compare external edits, append `--responses PATH`. Supply a JSON object keyed
  by the request hashes. Each value has a `templates` object mapping clue IDs to
  strings such as `"Who wore [C] for the [B] in the [A]?"`. Optional fields are
  `model`, `inputTokens`, `outputTokens` and `apiCostUsd`. Unknown usage remains null.
  Each import replaces the comparison in `refined/imported/`. Keep the response file.

Read `review.md` alongside `comparison.json` in the output directory. Every fact
must appear once. Invalid edits are flagged and the original draft remains available.
Check for misleading phrasing, invented claims and ambiguous answers before approval.
No edits enter production. The editor makes no paid calls and imports do not update
the production spending ledger.

For a separate paid benchmark only, set `ANTHROPIC_API_KEY` in the local process
and run `python3 -B -m scripts.research.nba.paid --cap-cents 25`. Choose a limit
from 1 to 25 US cents. This sends the same clue prompts as the local benchmark
to Sonnet 4.6 without tools. The application estimates spend at $3 per million
input tokens and $15 per million output tokens. Check pricing before reuse.
Each request reserves a conservative input allowance plus 400 output tokens.
This local estimate excludes taxes and runs separately from production's daily limit.
The ledger in `.research/nba/refined/claude-sonnet-4-6/` preserves the original
ceiling across restarts. Keep it in place. An unsettled request blocks further
calls until billing has been reconciled. Review results in the adjacent `review.md`.

### Creative pilot for five NBA athletes

After building the first five benchmark dossiers, run these commands from the project root.

```sh
python3 -B -m scripts.research.nba.creative --collect-only
python3 -B -m scripts.research.nba.creative --offline --ollama
```

The collector follows the English Wikipedia link in each cached Wikidata identity.
It stores article snapshots locally and extracts passages for ten manually selected
topics per athlete. A missing, ambiguous or repeated paragraph needs editorial review.
The second command uses the installed local Qwen3 8B model. It saves each response
by prompt hash so interrupted runs can resume. Use `--offline` alone to rebuild
the report from saved responses without contacting Ollama.

Open `.research/nba/creative/review.html` for the stories and image briefs.
The adjacent `drafts.json` records the evidence, article hashes, usage and flags.
Optional local `edits.json` suggestions are matched by ID, prompt hash and original
wording. The automated checks apply to raw drafts. Check the underlying citations,
clue specificity, intended difficulty and any suggested edits before approval.
An image brief still needs artwork and a visual spoiler check. No results publish
to the daily quiz or enter the production review queue.

For an explicitly authorised paid comparison, run
`python3 -B -m scripts.research.nba.creative_compare --cap-cents 25`
with the Anthropic key available to the process. This checks the cached Qwen prompt
hashes before sending ten batches to Sonnet 4.6. The creative pilot uses its own
local spending ledger and the same reservation rules as the paid editorial benchmark.
Keep the ledger in place. Omit the cap argument to regenerate the comparison offline.
Open `.research/nba/creative/claude-sonnet-4-6/comparison.html` for the original
model responses and flags. Editorial suggestions are excluded from this comparison.

For the second story trial, run `python3 -B -m scripts.research.nba.story_trial --ollama`.
An authorised `--cap-cents 10` run sends only the story prompts to Claude and
allows one formatting retry per invalid JSON batch within the same trial ledger.
Run without arguments to rebuild the cached report at
`.research/nba/creative/story-trial/comparison.html`. It retains the first
Claude image briefs. The headline uses the original checks for both rounds.
Additional flags for length, dollar amounts and hosting roles are review aids.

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

Each run and its summary carry a format. The legacy API default has content type `athlete_hint`,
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
| scripts/research/athlete_hints.py | Build league-specific prompts, check evidence URLs and resume per player |

The Python registry accepts a handler taking a job and an optional search
function. Offline handlers receive no search function. A question fixture
in `scripts/tests/test_daily_research.py` exercises routing without athletes.
Both Docker builds package all Python modules in this directory.

### Adding a format

1. Register a Spring `ResearchHandler` bean with a unique format and stable
   schedule key. Reserve `default` for NHL to preserve its daily IDs and cursor.
   Implement subject selection, any extra settings limits, worker fields,
   candidate checks and optional completion rules. Selection must be deterministic
   and free of side effects because concurrent commits may repeat it.
2. Register the matching tuple in Python's `HANDLERS`. The engine supplies
   `format`, `runId` and `resumeAt`. Emit one JSON object per candidate with
   a consecutive integer `index`. Keep payloads small enough that the entire
   serialized run stays below 390,000 bytes.
3. Exercise manual and scheduled runs, invalid output and resume. The question
   fixture in ResearchJobsTest runs a Python subprocess through the same queue
   without athlete fields. It is only registered in tests.

Each format owns independent settings, cursor and daily deduplication.
Formats share one FIFO queue and one lease. Manual request IDs are global.
Retries keep the original subjects, settings, format and accepted checkpoints.
Dossier runs snapshot per-player targets. Saved candidates and recorded gaps advance progress. Votes use consecutive saved indices.
Completing a generation run does not by itself count as editorial approval.

New records use `subjects` and `candidates`. Old NHL records and requests
remain readable via aliases. The NHL API returns both naming schemes. Send
one naming scheme per request. Upgrade all writers together before enabling
the queue because old binaries cannot read the new storage fields.

## Scheduled research emails

When a scheduled batch completes, each admin in `QUIZ_MONITORING_ADMIN_IDS`
with a verified account email gets a private message with batch counts and
a direct link to the saved review. The link still requires admin sign-in.
Scheduled failures link to the relevant run in history. Only the first failure
queues an alert. If a retry succeeds, the completed batch gets its own review
email. Manual batches, cancellations, skipped days and old runs do not trigger
messages. A failure alert is skipped if the run has already been retried.

The backend uses `quiz.auth.frontend-url` (`FRONTEND_URL` in production)
and the existing branded email template and SES sender. Production needs
the same SES sender identity and permissions as account emails. Real delivery
is restricted to the production research environment. The local profile uses
the in-memory `LocalEmailSender` inbox. No network email is sent in tests.

Set `quiz.research.reminder-hours` (environment `QUIZ_RESEARCH_REMINDERHOURS`)
to 1–720 for one follow-up per admin after that many hours. The default of
zero disables reminders. This setting applies to newly completed batches.
The dispatcher skips recipients who have already submitted the batch or
lost admin access. Drafts remain eligible. Reopening does not queue new mail.

The transaction saving a terminal run also records pending mail in the
existing research control item. Pending entries store admin IDs rather than
email addresses. Every 30 seconds, each replica checks for due entries.
The winning conditional write removes an entry immediately before the send.
Lookup failures before claiming can retry. To prevent duplicate sends after
an ambiguous result, the application does not automatically resend claimed
entries. A crash between claiming and delivery can lose a message. Check
server logs for skipped recipients or unconfirmed delivery. The dashboard
remains the source of truth for pending reviews.

## Admin voting

All research formats share the same voting API. Use the authenticated admin
session and CSRF protection described below. The server takes the reviewer ID
from the session. The client sends only a vote.

| Method and path under /v0/admin/research | Result |
|---|---|
| GET /runs/{id}/review | Current admin’s batch status and per-candidate results |
| POST /runs/{id}/review/submit | Submit one completed or stopped batch for the authenticated admin |
| POST /runs/{id}/review/reopen | Withdraw this admin’s submission and restore explicit draft choices |
| GET /runs/{id}/candidates/{index}/review | Counts, current admin’s vote, policy and approval status |
| PUT /runs/{id}/candidates/{index}/review | Send `{"vote":"UP"}` or `{"vote":"DOWN"}` and receive the updated result |

Indices start at zero. Votes are private drafts until **Submit review**.
Submitting requires a completed or stopped run with saved hints. Every omitted candidate counts as a
downvote from that reviewer. Only submitted reviewers enter the denominator.
Repeating submission has no effect. Submitted choices are locked until
**Reopen review**, which withdraws that admin’s votes immediately and restores
the explicit choices as drafts. Other reviewers’ submissions remain in force.
Approval requires the minimum respondent count and inclusive percentage
of upvotes, without rounding.

| Spring configuration | Default | Allowed values |
|---|---|---|
| `quiz.research.approval-percent` | 60 | Integer from 1 to 100 |
| `quiz.research.minimum-responses` | 1 | Positive integer |

With the defaults, zero votes leave a candidate unapproved. One upvote
approves it, a 1–1 split removes approval and a 3–2 result qualifies exactly.
Raise the minimum when multiple reviewers must weigh in before approval.
Apply the same configuration to all replicas. Results use the current policy
on every read, including older ballots. Votes by former admins remain recorded.

DynamoDB stores each batch in a separate `REVIEW#<runId>#batch` item.
Each reviewer has an independent set of choices and submission flag.
A transaction updates the batch, status summary and approval counts together.
Local storage uses a locked snapshot. Upgrade all replicas together.
Legacy per-candidate votes become unsubmitted drafts, even if previously
approved. The first edit or submission copies those choices to the new batch
record. The old records remain available and never count twice.

Voting does not publish content or create an audit history. Each approved
hint counts once toward the player’s five-hint target.

## Decisions and roadmap

1. Spring owns scheduling, authentication, job state and worker supervision.
   Python gets one job over stdin and returns one candidate per stdout line.
   This keeps database credentials out of the worker and centralizes ownership
   checks. Local files support development. DynamoDB coordinates replicas.
2. The management dashboard handles defaults, manual overrides, progress,
   cancellation and retries. The library also supports targeted gap filling.
3. Harden sourced Python research. Cache profiles,
   validate sources, check answer leaks and detect similar stories.
4. The review interface distinguishes unanswered candidates from downvotes. Store edits, reason tags and comments.
   A changed vote can put a player back in the eligible pool.
5. Add YouTube discovery, watch links, timestamp confidence, spoiler and
   rights notes. Keep discovery separate from media acquisition.
6. Use the scheduled review emails described below. Retrieve relevant positives, negatives and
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

## Daily research budget

The production research worker shares a $5 USD daily allowance across leagues,
manual runs, schedules, retries and replicas. The date is set when a request
is authorized, using Toronto time. The budget resets at local midnight.
This limit covers the app’s research requests only. Other API clients,
infrastructure, taxes and future provider price changes are outside it.

Before each call the Python process waits for Spring to reserve $3.25 in the
versioned DynamoDB CONTROL item. This conservatively allows for a short initial
prompt, one basic web search, a full 1M-token follow-up context and output.
The reservation includes the model ID selected by Python. Spring checks
that it has pricing for the requested model before approving a paid call.
Deploy both parts together. The worker reports usage before validating hints.

Sonnet 5.6 estimates use [Anthropic standard pricing](https://platform.claude.com/docs/en/about-claude/pricing)
of $2 per million input tokens, $10 per million output tokens, $0.10 per
million cache reads and $2.50 or $4 per million cache writes (5 minutes or
1 hour). Unspecified cache lifetimes use the higher rate. Each
[web search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool)
adds $0.01. Round up to a whole microdollar once per request. Existing spend
records keep the estimates made at settlement.

Unused funds are released on a valid usage report. If a worker dies or billing
data is missing, its reservation stays counted until midnight. When less than
$3.25 remains, the next paid request is blocked even if some budget is unused.
The run stays at the front of the queue and resumes after Toronto midnight
without using another retry. Cancel to stop future spending. Mock research does not consume the allowance. Rolling back to an
older worker without these checks removes the cap, so disable research first.

## Research performance

In **Admin → Research → Research performance**, choose 7, 30 or 90 days.
The optional end date defaults to today in Toronto. Use **View report** to
load paid activity across leagues and **Download daily CSV** to save a snapshot.
The admin API accepts `GET /v0/admin/research/analytics?days=30&through=2026-12-27`.

- The budget transaction records reservations and reported costs in a durable
  `SPEND#YYYY-MM-DD` record keyed by Toronto request day. Generated candidate
  index ranges are saved atomically with their checkpoints. The report reads
  these records independently of the recent run list. No pre-tracking backfill.
- Spend is an estimate from provider usage at the configured rates. It includes
  retries and paid calls yielding zero usable options. Missing usage is flagged
  separately. Mock calls and temporary holds contribute no spend.
- **Model usage** groups reported input, output, cache writes, cache reads
  and web searches by model across the selected dates. Daily CSV includes
  these counts across models. Check tracked requests against total requests.
  Untracked days have blank token fields. Older spend records cannot supply
  missing token counts.
- **Hint categories** groups saved options by category using the original
  run and current submitted reviews. Missing labels appear as Uncategorized.
  Download category CSV for period totals. A single paid call can produce
  several categories, so spend is reported for the whole period.
- Cost per approved hint divides total reported spend by total approved options
  across the period. Approval rate divides approved by reviewed options. Both
  show a dash when the divisor is zero. CSV approval rates are fractions.
- Reviewed means enough submitted responses for the current approval policy.
  Draft votes do not count. Later reviews and reopenings change results for
  the original request day. Compare periods with similar review coverage.

## Choosing the research provider

Set the Anthropic model in [scripts/research/config.py](../scripts/research/config.py).
Scheduled and manual research and the standalone hint generators use this default.
The logo tool still accepts an explicit `--model` override. Before enabling a new
model, add its verified rates to `ResearchBudget.kt`, update the reservation
check in `ResearchJobs.kt` and review the request allowance. Redeploy together.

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

## Diagnosing low research yield

Filter the app logs by run ID. For each worker execution, pair the numbered
`Research authorized` and `Research settled` entries with `research_request`
on stderr. Divide costMicros by 1,000,000 for estimated USD. Call numbers restart
on resume. A budget pause does not authorize a new charge. An authorization with
no settlement is an unresolved hold, so check provider usage separately.

The request event includes the athlete position, category targets, model usage,
search errors, stop reason, source count, validation failures and accepted counts.
Accepted means the Python validator passed the option. Check the run record for
durably saved counts. Missing options without rejection counts can mean the
provider supplied fewer options. Raw prompts, responses and links are omitted.
Capture logs promptly, as these diagnostics are not retained in the daily ledger.

## Dossier generation

New dashboard requests default to **Standard** (31 options). **Quick** requests
one per category (11). **Custom** accepts 0–5 per category. Each run may request
at most 500 options. Existing schedules retain their quantities until saved.
The live worker reads the relevant sections and league rules from the bundled
[research guide](../src/main/resources/research/research-specification.md).
A full Standard dossier currently takes six provider calls per player, Quick
takes five, and each call allows one web search. Partial runs skip completed
categories. A scheduled dossier waits for the previous scheduled run of the
same format to leave the queue before starting another.

With gap filling enabled, targets are reduced by submitted approvals for the
same player and category across runs at queue time. Pending options and
uncategorized legacy hints do not satisfy category targets. The library
can request a Standard top-up for one athlete without moving the roster cursor.
Disable gap filling for a fresh batch of alternatives.

Review the clue, attribution and source before use. Media ideas are leads.
Download the batch as Markdown to see the available options and gaps.

A short or empty result records the missing count and advances to the next
athlete. If every athlete is empty the batch fails and can retry from the
start. Interrupted batches resume from the last checkpoint. Provider errors can still stop a batch. Retries can incur additional charges.
The engine never publishes these hints automatically.

## Running locally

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

### Athlete pools

New batches use the 2026 roster field `isAllStar`. While any all-star in
any league has fewer than five approved candidates, general batches select all-stars first. Once all have five approvals,
the full pool opens. Dossier eligibility uses the requested category targets.
Legacy batches continue to use the five-approval threshold. Each approved candidate counts once across all runs and formats for
that league and player ID. Blank reviews and rejected candidates do not count.
Local mock approvals count in the local research store. Keep development and
production tables separate.

A league with no eligible players skips its schedule and returns a conflict
on manual requests. A batch can be smaller than requested. Previously saved
hints remain reviewable. At claim time an outdated legacy batch with ineligible
subjects is cancelled with its checkpoints intact. Retrying it requires all
remaining subjects to qualify. An already running worker finishes its snapshot.

The dashboard opens on **All leagues** (topic `all`). Each manual or scheduled
batch rotates through eligible NHL, NBA, MLB, NFL and EPL players in that order. Ten athletes
means two per league when each has at least two eligible players. A smaller batch continues the rotation on the next run.
Each roster wraps independently. Mixed subjects use IDs such as `nba:123`
because numeric IDs can collide across leagues. The worker uses the prefix
to select the league for each prompt. Single-league batches retain raw IDs.

Select `nhl`, `nba`, `mlb`, `nfl` or `epl` to manage an individual league.
Each choice has independent settings and a separate cursor. Existing NHL
schedules continue unchanged. To switch to a single mixed daily batch,
disable any individual schedules first and enable **All leagues**.
Running both can repeat players and increase costs. API requests without
a format still use NHL for compatibility.

### Management dashboard

Both admin tabs check `GET /v0/monitoring/admin-access` before loading data.
This endpoint stays available when research is disabled. Signed-out visitors
get a sign-in prompt and signed-in players get a link back to the quiz.
Only admins see whether research is enabled. Each data endpoint continues
to enforce its own access checks.

With the backend running, start the frontend using `npm run dev` in
`frontend/`. Sign in on the quiz homepage, open **Admin → Research** at
`http://localhost:5173/admin?tab=research` and verify **Mock · offline**.
The badge reports which provider path the server selects. It does not test
credentials or measure spend. Paid actions prompt for confirmation.

- **Daily schedule** controls defaults and automatic runs for the selected
  format. Use an IANA time zone such as `America/Toronto`. Saving an enabled
  schedule after its start time can trigger today's batch within a minute.
- **Run now** queues a separate batch even with the timer off. Changing these
  quantities leaves the schedule alone. If submission fails, retry the same
  quantities in the same tab to reuse the request ID.
- **Approved library** loads submitted approvals across batches on demand.
  Choose an athlete, add five options to the builder and order them from
  hardest to easiest. Download before navigating away. The JSON draft contains
  editor notes and source links. It is unsuitable for direct publication.
- **Run history** lists all formats. It refreshes every five seconds during
  active jobs and every 30 seconds otherwise. Cancel keeps saved candidates.
  Retry resumes incomplete work until three attempts have been used.
- **Stop and review** permanently ends a running, budget-paused, failed or
  cancelled batch with saved hints. It keeps draft votes and opens the saved
  hints for submission. A request already authorized may still incur a charge.
  Other jobs and future scheduled runs are unaffected.
  The control record stores recent summaries alongside job updates. Older
  records without a summary fall back to loading the corresponding run.

For a smoke test, leave scheduling disabled, queue one athlete with two hints
and check that history reaches two saved candidates and one completed athlete.

### Reviewing saved hints

In **Admin → Research → Run history**, select **Review hints** on a batch
with saved candidates. The shortcut `/admin?tab=research&review=latest`
opens the newest completed or stopped athlete batch in recent history. Links from run
history keep the specific run ID. Partial batches show the hints saved at
the time you opened the page. Reload to pick up later results.

Select a player or use Previous and Next player. Each row displays the saved
text, an HTTPS source when provided, the current admin’s choice and the
overall result. Approve and Reject save a draft immediately. Use **Submit
review** at the bottom of the page to finalize all players in the batch.
Check the unanswered count before confirming. In run history, **Awaiting my
review** includes Pending review and In progress batches. Clear the filter
to see Reviewed batches and use **View review → Reopen review** to edit.
The research job status remains separate from your review status. Mock hints are placeholders
for testing this workflow. Opening a batch never launches new research.

### API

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
| GET /budget | Current Toronto day, limit, usage including reservations and request hold in USD microdollars. |
| GET /mode | Server-selected AI mode as a boolean live flag. No credentials are returned. |
| GET /formats | List registered content types, topics and schema versions |
| GET /settings | Read defaults. Both settings routes accept query parameters such as `?contentType=athlete_hint&topic=nhl&schemaVersion=1`. |
| PUT /settings | Replace defaults. Omitted fields revert to initial values. |
| POST /runs | Required requestId UUID and optional subjectCount, candidatesPerSubject and format object. Returns 202 with a summary. Replaying an ID returns the existing job. |
| GET /library | Approved athlete options across submitted ballots |
| GET /runs | Last 100 enqueued or retried runs with counts |
| GET /runs/{id} | Settings snapshot, subjects, status, attempts and saved candidates |
| POST /runs/{id}/cancel | Cancel queued or running work. Finished runs stay unchanged. |
| POST /runs/{id}/stop | Finalize saved athlete hints for review. This run cannot resume. |
| POST /runs/{id}/retry | Requeue failed or cancelled work with remaining attempts. |

Example full settings body with the timer enabled:

```json
{"enabled":true,"time":"06:00","zone":"America/Toronto","subjectCount":10,"candidatesPerSubject":6,"categories":{"story":5,"image":1},"missingOnly":true}
```

The timer starts disabled. It checks once a minute and catches up after the
configured time on the same local day, including when first enabled. It does
not backfill prior days. Changing the time does not retrigger a completed slot.
Manual runs ignore the timer switch. Each job snapshots 1–50 subjects. Legacy requests without category
plans retain the 1–10 range. The pools use the 2026 NHL, NBA, MLB, NFL and EPL face rosters.
It is temporary and independent of the daily master athlete list. Local runs use synthetic output and incur no AI spend. Production runs can incur charges.

## Operations and storage

The worker polls every five seconds. The queue holds at most 100 runs.
Each attempt gets a fresh UUID token, 30-second heartbeats, a five-minute lease
and a one-hour deadline. Cancelling invalidates ownership immediately. A blocked
child is killed on the next watchdog check. Abandoned jobs can be reclaimed
up to three attempts total. Explicit process failures require a manual retry.
A failed write or a restart can replay uncommitted work. The worker gets a
fixed executable and script path, minimal environment, a JSON input document
and a zero-based resume offset. Kotlin checks sequence and delegates payload validation to the handler,
then persists each full candidate before advancing. Worker stderr goes to logs.

Local mode uses an atomic file replacement under `.research/` and a process
lock. Configure `QUIZ_RESEARCH_DIRECTORY` for an alternate local directory.
Local snapshots rewrite all history, appropriate for development only.
Use `QUIZ_RESEARCH_PYTHON` and `QUIZ_RESEARCH_WORKER` to override paths on
the server. Both container build paths include Python and the worker.

With `QUIZ_STORAGE=dynamo`, enabling the feature uses the existing DynamoTables
startup helper with `QUIZ_RESEARCH_TABLE` (default `sports-quiz-research`).
It needs table and TTL setup permissions plus strongly consistent reads and
transactional puts. Existing tables also need `dynamodb:Scan` to rebuild
approval counts from earlier ballots on upgrade or when the voting policy
changes. Voting writes the updated ballot and counts in one transaction.
Keep the same approval policy across replicas. Confirm IAM before enabling. All replicas
must share the same regional table. The CONTROL item holds queue, recent IDs,
cursor, settings and lease. Each RUN# item holds one job and its checkpoints.
Every queue mutation compares the control revision and writes both records in one
transaction. No process-local mutex is relied on between replicas. The active
queue head is the global execution lock. No separate athlete lock is needed
while there is one active run. Before adding parallelism, add athlete-level
claims and verify cancellation and budget enforcement across workers.

The current engine uses full-record writes and retains run IDs for deduplication.
Do not store video, transcripts or long research payloads inline. Split paid
generation into per-candidate records before scaling up. No retention policy,
feedback database or
branch export is active in this phase.

## Checks

```sh
npm --prefix frontend test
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
