# Face quiz roster years

Face quiz setup now has a **Roster year** selector. Team choices, league choices,
question limits and team hints all use the selected roster year. For NBA, NHL and
EPL, the year means the **season start year** (2026 means 2026–27). MLB and NFL
use the named calendar-year season. A roster is a dated snapshot, not every
player who appeared at any point that season.

The original five flat files under `src/main/resources/data/faces/` are retained
unchanged as the 2025 archive, following the original dataset designation. Their
exact capture dates and season boundaries were not recorded. We cannot reconstruct
historical image content from those URLs: providers may update headshots in place.

`data/faces/seasons.json` registers selectable years, resource directories,
leagues, coverage labels and notes. The selector and API default to the current calendar year
when available, otherwise the latest available year. An explicit selection takes
precedence. Unsupported years and unavailable teams are rejected; there is no
fallback to another year's roster. Logo quizzes do not accept a year.

## 2026 collection (updated 25 December 2026)

Both years use numeric labels. Roster coverage is complete for the selected snapshots. Live portrait verification is still pending.
Playable data combines original identity records with separately researched additions.
Team membership was researched afresh; the old roster files were not copied wholesale.
The catalog exposes only the available teams.

| League | Season / source roster | Teams | Imported players |
| --- | --- | --- | ---: |
| NBA | 2026–27, 19–22 December roster sources | All 30 teams | 527 |
| NHL | 2026–27, 9 November to 22 December | All 32 teams | 816 |
| MLB | 2026 dated snapshots, mostly 3–9 August; exceptions below | All 30 teams | 775 |
| NFL | 2026, active rosters viewed 24 December | All 32 teams | 1,689 |
| EPL | 2026–27, Premier League squad pages viewed 24 December | All 20 clubs | 618 |

The five snapshots include **4,425 players across 144 teams**. All NBA roster
entries have been imported. The five superseded MLB listings are still excluded.
Team sources, dates, counts and exclusions are in
[`2026/provenance.json`](../src/main/resources/data/faces/2026/provenance.json).
That file records the source URL, source dates where available, imported counts,
missing verification checks and scope. Sources are mainly Wikipedia season roster tables, with the current team roster tables
used for Houston and Utah because their season articles were older. The Utah July
table still listed Cody Williams and John Konchar; the December table puts Josh
Green on Utah and Cody Williams on Minnesota. This avoids duplicate or stale team
assignments. Sources have not been independently confirmed with every club.

The complete NBA membership research is saved in
[`nba-roster-research.json`](../assets/face-rosters/research/2026/nba-roster-research.json).
It contains all 30 team lists, source dates/URLs and four explicit identity mappings
for short names, suffixes and transliteration (Jimmy Butler, Ron Holland II,
Jakob Pöltl and Sviatoslav Mykhailiuk). Imported players retain their stable IDs;
source name variants are also accepted answers.

The [NBA identity registry](../assets/face-rosters/identities/nba.json) adds 92
players with NBA.com profile and portrait links. Their IDs use the `nba-` prefix
to keep NBA.com codes distinct from archived ESPN IDs. The 70 easy/medium
players include Ben Simmons based on his [All-Star history](https://www.nba.com/player/1627732/ben-simmons/bio).
Drew Peterson remains on the dated Bulls roster because [Chicago waived him](https://www.nba.com/bulls/news/bulls-waive-drew-peterson)
after the snapshot. To review the images, run
`python3 scripts/review_mlb_headshots.py --league NBA > /tmp/nba-review.html`
and open the file in a networked browser.

The [EPL snapshot](../assets/face-rosters/research/2026/epl-roster-research.json)
uses the Premier League's 2026/27 squad tabs, including listed youth players.
It covers Coventry City, Hull City and Ipswich Town alongside the 17 returning clubs.
Each profile code links a squad name to a portrait. The importer preserves 378
archived IDs and accepts the current display name, including Ben White for Benjamin White.
The [240 additions](../assets/face-rosters/identities/epl.json) use IDs prefixed
with `pl-` and portrait URLs derived from the [FPL image format](https://github.com/dhruvgupta2109/fplmanager).
These links have not been downloaded or visually checked. Some may serve placeholders.
Generate the review page with `python3 scripts/review_mlb_headshots.py --league EPL > /tmp/epl-review.html`.
The 22 easy/medium players include 19 returning selections and three more from
the [2026 PFA Team of the Year](https://www.thepfa.com/news/2026/8/25/pfa-awards-2026-premier-league-winners).

The [NHL snapshot](../assets/face-rosters/research/2026/nhl-roster-research.json)
covers 816 players listed in 32 season roster tables. The tables include injured
players and reflect different update dates from November 9 through December 22.
Vancouver lists two players named Elias Pettersson. The defenseman (25) uses
the archived middle initial N. to distinguish him from the center (40).
Utah uses the Mammoth team ID. The archive retains its original Arizona label.

The import reuses 699 archived identities and adds 117 [Elite Prospects
profiles](../assets/face-rosters/identities/nhl.json). Portraits can show older
teams. The 85 easy/medium players include previous eligibility, 31 players
from the 2024 All-Star selections and Logan Couture from 2012.
Run `python3 scripts/review_mlb_headshots.py --league NHL > /tmp/nhl-review.html`
for a browser check of downloads and a visual review of the labelled images.

The [NFL snapshot](../assets/face-rosters/research/2026/nfl-roster-research.json)
uses all 1,689 rows marked ACT on the 32 NFL.com team pages indexed December
23–24. Practice squad and reserve players are excluded. Active counts range
from 51 to 53. The source dates describe index captures, not transaction times.
Team-specific mappings distinguish the two Marcus Harrises and the two Justin
Jeffersons. The 2025 archive stays unchanged.

The [NFL registry](../assets/face-rosters/identities/nfl.json) adds 362 identities.
358 use the image linked beside the name on NFL.com. Marlen Sewell and Justin
Jefferson (Browns) use club photos, Jack Browning uses FOX and Riley Wilson III
uses his University of Arizona portrait. New IDs are namespaced asset identifiers.
Run `python3 scripts/review_mlb_headshots.py --league NFL > /tmp/nfl-review.html`
to check the images in a networked browser. Downloads and visual review remain
unverified. The 168 easy/medium players include prior eligibility, 24 additions
with historical Pro Bowl evidence and 58 returning players matched to the
2026 Pro Bowl Games (2025 season). This is a curated pool, not a prediction
of honors for the 2026 season.

MLB research is saved in
[`mlb-roster-research.json`](../assets/face-rosters/research/2026/mlb-roster-research.json).
The 780 sourced entries cover **775 playable players**. Five older team listings
were superseded by later snapshots. All 215 previously missing players now have
profile and portrait IDs from MLB or MiLB. Team assignments follow the dated
rosters even when the portrait source lists a newer team.

Run `python3 scripts/review_mlb_headshots.py > /tmp/mlb-review.html` and open
the file in a networked browser. It loads the quiz URLs and counts decoding
failures. Check the labelled portraits visually for placeholders or wrong faces.

The MLB identity registry adds **246 player records**. Their sources and
verification details are in
[`identities/mlb.json`](../assets/face-rosters/identities/mlb.json), separately from
the original 2025 archive. These records link a named player profile to a published,
indexed portrait. ESPN IDs are retained where available; FOX, MLBAM and FantasyPros
identity/asset IDs are namespaced to prevent numeric collisions between providers.
12 additions have All-Star evidence for the existing difficulty
classification; the other additions default to the broader player pool.

**Verification levels:** player/profile IDs and indexed portrait associations have
been checked. Direct image HTTP/download checks and manual visual review have not
been completed because direct downloads are blocked in this environment. These
limits are recorded on each identity entry; images remain current provider URLs,
not historical image snapshots. Indexed descriptions alone are not sufficient when
profile IDs disagree: a roster result incorrectly labelled a Ryan McMahon image
as Gerrit Cole. That candidate was rejected; Cole uses his dedicated FOX portrait.
Ryan McMahon's archived ID and portrait remain unchanged.

Most MLB snapshots are active rosters from **3–9 August 2026**. Three use different
dated sources because the season pages expose full-season participants instead
of a dated active roster:

- Colorado: Opening Day roster announcement on **25 March**, reported by
  [Sports Illustrated](https://www.si.com/mlb/rockies/onsi/news/colorado-rockies-make-roster-official-opening-day).
- Milwaukee: World Series roster, dated to its first game on **23 October**.
- New York Yankees: ALDS roster, dated to its first game on **3 October**.

Postseason dates identify the applicable series, not the article's edit date;
provenance uses `sourceRosterDate` and a date-basis explanation for those two teams.
This is **not a December roster, a common transaction cutoff, or every player who
appeared in 2026**. Injured/inactive players outside these rosters are not included.

The two Max Muncys are imported with different IDs using team-qualified mappings.
The Angels pitcher José Fermín now has a distinct identity and portrait, separate
from the Cardinals infielder. Team-qualified mappings select the correct person. Five older listings are also withheld after checking transaction sources:
Doyle, Senzatela and Vodnik on Colorado; Arias on Cleveland; Schreiber on Kansas City.
Their later sampled teams are White Sox, Brewers, Marlins, Mets and Yankees.
The Athletics display as **Athletics**, retaining `mlb-oakland-athletics` solely as
the existing stable team ID. Original 2025 labels/data remain unchanged.

Existing accepted answers, player IDs and image URLs were retained only for exact
identity matches (including unambiguous existing accepted names). Images have not
been downloaded or visually rechecked; an older jersey may appear. `isAllStar`
retains the old curated difficulty eligibility, **not** a claim about selection
to the new season's All-Star event. For MLB, the importer also promotes 32 returning
players based on [MLB's 2026 list](https://www.mlb.com/news/mlb-team-by-team-breakdown-of-2026-all-stars).
These changes use player IDs and names and apply only to this snapshot. Easy/medium league quizzes still use that
classification; team quizzes and hard league quizzes can include all imported
players. Setup limits question count to the actual eligible pool.

## Reproduce researched roster imports

```sh
# Print coverage without modifying files:
python3 scripts/import_face_roster_research.py assets/face-rosters/research/2026/nba-roster-research.json
# Rebuild the versioned NBA data and its provenance:
python3 scripts/import_face_roster_research.py assets/face-rosters/research/2026/nba-roster-research.json --write
```

For EPL, MLB, NFL or NHL, substitute `epl-roster-research.json`, `mlb-roster-research.json`, `nfl-roster-research.json` or `nhl-roster-research.json` in the commands above.

For MLB, the importer also loads validated additions from
`assets/face-rosters/identities/mlb.json`; it never overwrites the original pool.
Verification metadata is kept out of the playable face JSON and API responses.

Outside EPL, the importer matches exact normalized names and existing accepted names, with
explicit reviewed overrides where necessary. An override can be qualified as
`Team name::Player name` to distinguish two people with the same full name.
Researched team renames can keep an explicitly verified existing `teamId`.
Source-backed `withheldPlayers` entries prevent known false matches and suppress
superseded membership records. Unmatched or ambiguous identities
remain pending. It does not guess image URLs. Duplicate identities, conflicting
team assignments, unknown teams, invalid mappings and future-dated sources fail
before writing. It cannot overwrite the unversioned 2025 archive. The catalog and
other leagues are preserved; update coverage notes separately when expanding data.

## Collect more data

A dependency-free collector stages ESPN JSON responses for all five leagues:

```sh
python3 scripts/collect_face_rosters.py --year 2026 --league ALL
# Or one league, using a fresh destination for another run:
python3 scripts/collect_face_rosters.py --year 2026 --league NBA --output /tmp/face-roster-review
```

Default output: `assets/face-rosters/research/2026/<league>/`, containing raw
responses, `players.draft.json` and provenance. It never updates the playable
resources or catalog. No API key is required. A completed draft is not overwritten;
choose a new output directory for a fresh collection. A failed league exits
nonzero, and the remaining leagues are still attempted.

NBA/NHL requests use provider season 2027 for season start year 2026; MLB/NFL/EPL
request provider season 2026. **Verify the returned season semantics before using
the results**, particularly soccer. These provider mappings have not been verified
with live API responses in this environment: outbound Python downloads fail DNS,
and the web tool could not access the JSON endpoints. Missing season metadata is
recorded as unconfirmed, never proof that historical data was returned. An explicit
season mismatch fails the collection. Empty rosters, missing headshots, duplicate
identities and detected pagination also fail rather than silently dropping players.

Before importing a draft:

1. Confirm the requested season, roster date and all expected teams are present;
   compare with league/club rosters and resolve any missing season metadata.
2. Reconcile `teamId` against the existing team IDs. New/promoted teams may need new
   IDs; provider team spelling can differ. The current collector uses name matches
   and a generated ID for unknown names, so review these explicitly.
3. Review new players' accepted answers and difficulty eligibility; inspect headshots.
   EPL draft IDs/headshots come from ESPN, whereas the old EPL pool uses another
   provider. Do not carry numeric IDs or eligibility between those providers.
4. Put reviewed flat player lists under `data/faces/<year>/<league>.json` and update
   provenance. Expand that year's `leagues` in `seasons.json` only when the file exists.
5. Update coverage notes as teams are added; set `complete: true` only after the
   advertised coverage is complete. The default follows the calendar year independently of this flag.

For reliable archived images, mirror approved pictures into versioned object
storage; a year in a roster filename does not freeze a provider's CDN image.

## API

- `GET /v0/quiz/face-seasons`: year, label, available leagues, completeness and notes.
- `GET /v0/quiz/teams?year=2026&leagues=NBA`: teams/counts for that year. Each option
  includes `allStarCount` for calculating easy/medium league limits.
- `POST /v0/quiz`: optional `year` alongside `type: "FACE"`. Omission selects the
  default above, preserving existing callers. Example:

```json
{"type":"FACE","year":2026,"leagues":["NBA"],"difficulty":"HARD","numberOfQuestions":10,"teamIds":[]}
```

Quiz creation/review responses and persisted results retain `year`. Old results
without that field remain readable; no Dynamo table/index migration is needed.
Face roster data continues to load from packaged JSON in production, independently
of Dynamo persistence for accounts/results.

## NHL and MLB story hints

The face quiz looks up player IDs within the selected league in
`src/main/resources/data/faces/hints/nhl.json` or `mlb.json`. These authored
clues are separate from the daily research review queue and its approval counts.
Each difficulty gets a standalone clue. Players without a set retain the team
hint. Sources stay outside the quiz in `assets/face-rosters/hints/nhl-sources.json`
and `assets/face-rosters/hints/mlb-sources.json`. Each entry links to a shared
research file, an MLB player biography or individual sources by difficulty.

For manual authoring, pipe lines in the format `ID|easy|medium|hard|source`
to `python3 scripts/add_nhl_hints.py` for hockey or
`python3 scripts/add_nhl_hints.py --league mlb` for baseball. Use an HTTPS URL or project research file.
Pick three distinct stories. Try a memorable play, a surprising connection
and a detail from early life. Avoid predictable sequences of roster facts.

For optional paid generation, install the Anthropic SDK from
`scripts/python/requirements.txt` and set `ANTHROPIC_API_KEY` in the shell
environment. Never put the key in frontend code or commit it.
Run `python3 scripts/add_nhl_hints.py --generate 3` to attempt three missing
All-Stars. Add `--league mlb` for baseball. The standalone paid command
calls Anthropic directly and does not use the dashboard’s mock mode.
Each attempt uses one model request with up to four web searches.
Only one writer should run at a time. Each accepted player is saved immediately.
Rerun to skip completed IDs. Review facts against the saved sources before
publishing. A matching search URL alone does not verify a claim.
