# Agent ticket dispatcher

Run from the repository root with Python 3.10+ on macOS or Linux. The [dispatcher](../scripts/dispatcher/) processes **one ticket per invocation**. It has no background schedule. The default command reads GitHub and checks eligibility. Only `--run` can start a paid turn, change issue status, commit, push, create a PR or merge it.

## Try it offline

```sh
python3 -B -m scripts.dispatcher --mock
python3 -B -m unittest scripts.tests.test_dispatcher
```

The demo creates a disposable Git repository and bare local remote. A simulated worker makes partial progress, hits a usage limit and resumes after a simulated cooldown. It commits and pushes locally, records one simulated PR and removes the temporary repository. No GitHub or model credentials are used.

## First GitHub run

1. Review and merge the dispatcher and [issue form](../.github/ISSUE_TEMPLATE/agent-task.yml) into `main`. Worktrees start from fetched `origin/main`, so uncommitted changes in your current checkout are excluded.
2. Use a trusted, isolated operator account with Git identity configured and no production credentials. Use a recent GitHub CLI with access to read collaborator permissions, manage issue labels, read checks and open and merge PRs. Enable squash merging in the repository. Git must be able to push branches to GitHub using the same origin URL used for fetch. Verify `gh auth status` and `codex login status`. The worker requires ChatGPT login and the Codex CLI flags used in [worker.py](../scripts/dispatcher/worker.py). It does not switch to API billing. Check plan and auto-recharge settings separately.
3. Set the trusted approver to the GitHub login of the person permitted to release work. Create the five labels once.

```sh
APPROVER=your-github-login
python3 -B -m scripts.dispatcher --approver "$APPROVER" --setup-labels
```

4. Create an **Agent task** with title `[Agent] Document frontend test commands`. When the configured approver creates a valid task with the exact `[Agent] ` prefix, the next run can spend credits and merge it without a label. This includes existing open tasks. Use the fields below and leave **Context** blank. Omit the prefix to keep a draft. For other authors or unprefixed titles, the trusted approver must apply `agent:ready` after the last edit.

```markdown
### Outcome
Make it easy to run one frontend test or the complete suite.

### Scope
README frontend section only. Preserve existing setup instructions.

### Allowed files
README.md

### Acceptance criteria
- Explain how to run the full frontend test suite.
- Include a working example for running just the DailyPlay tests.
- Document what the frontend production build prepares.

### Verification
Compare the commands against frontend/package.json and frontend/tests/DailyPlay.test.mjs.
```

5. Preview the oldest ticket. Confirm the issue number and branch before opting into real execution. Keep only one ready ticket during the pilot.

```sh
python3 -B -m scripts.dispatcher --approver "$APPROVER" --dry-run
# Live execution uses Codex credits and writes to GitHub.
python3 -B -m scripts.dispatcher --approver "$APPROVER" --run
```

6. Keep the dispatcher running through CI. It opens a tracking PR with evidence and `Closes #<number>`, then polls GitHub every 15 seconds for up to 20 minutes. It requires a successful `test` job from the `CI` workflow, no other pending or failed checks, and a clean merge state. It rechecks approval and requests a squash merge into `main` pinned to the verified commit. Repository protections still apply. Successful merges clear dispatcher labels. Existing archived PRs are excluded. Merging to main can trigger deployment. Check workflow path filters for scripts-only releases.

## Ticket rules and checks

Keep the exact Markdown headings in order with optional **Context** last. Use one bullet per criterion and 1–25 exact repository-relative paths. No directories, wildcards, deletions, symlinks, binary changes or files above 500,000 bytes. The dispatcher checks all tracked and non-ignored new paths and verifies the staged diff before committing. It requires a structured agent report with evidence for every criterion. **Human review is still required** to judge that evidence.

| Allowed scope | Independent checks in addition to git diff --check |
| --- | --- |
| README.md or Markdown under docs/ | Agent evidence and PR CI |
| TypeScript, CSS and .mjs under frontend/src/ or frontend/tests/ | Offline npm ci, npm test and npm run build |
| Kotlin under src/main/kotlin/ or src/test/kotlin/ | Offline Gradle tests |
| Python under scripts/research/ or scripts/tests/ | Python unittest discovery |

Code checks use a temporary copy of the staged snapshot. Frontend and Python use the Codex sandbox. Kotlin uses the offline Docker runner below. Preload dependencies and caches on the trusted host. Missing dependencies or failed checks block publication. The runner never executes shell text from a ticket. Keep CI, credentials, billing, production configuration and destructive maintenance in human hands. File restrictions cannot enforce the meaning of changes inside permitted files. Treat repository code as trusted before running it. Workspace write restrictions do not guarantee that other local files cannot be read. Use a dedicated account or isolated machine before unattended use.

## Kotlin verification and blocked runs

Gradle needs writable caches and local TCP even in offline mode. Spring tests also listen on loopback. Start Docker and build this image once from a trusted checkout, then rebuild when the wrapper or build dependencies change.

```sh
docker build -f scripts/dispatcher/gradle.Dockerfile -t sportsquiz-gradle-checks:local .
```

The image preparation downloads JDK 21, Python and Gradle dependencies using build metadata and a synthetic test. The dispatcher streams the staged snapshot to a fresh unprivileged container with a private loopback network, no external network, no image pulls and no host mounts. A failed check keeps its diagnostic log locally at the printed path. Review and delete it when finished.

Run `python3 -B -m scripts.dispatcher --check-issue 1 --approver "$APPROVER"` to inspect approval and format without starting a run. The dispatcher reports the exact labels if approval is missing.

After a check failure, inspect the staged diff in the retained worktree. Resolve the environment issue, remove `agent:blocked` and reapply `agent:ready` as the trusted approver. To verify and publish just that ticket without invoking the model, run the following with the correct number and login.

```sh
python3 -B -m scripts.dispatcher --approver "$APPROVER" --run --resume-checks 1
```

Recovery requires the same ticket content and staged snapshot as the saved report. For legacy failures that discarded the report, add `--evidence tickets/issue-1-evidence.json` for the reviewed issue 1 snapshot only. The recovery file binds the base, staged index entries and criteria to the reviewed evidence. Checks still have to pass. If an operational interruption leaves an active journal, the standard `--run` resumes it. Never edit the journal to fake successful checks.

## Worktree location

Run the dispatcher from the primary checkout. New branches use `.worktrees/issue-<number>` inside that checkout. Git and Docker ignore this directory. Locks and journals stay in the private state directory below. Recovery can reuse an older worktree there. If both locations exist for one issue, inspect `git worktree list` and resolve the conflict before retrying.

Moving a worktree changes where files are edited. Commits still require write access to the shared Git metadata in the primary checkout.

## Queue and recovery

Run `python3 -B -m scripts.dispatcher --queue --approver "$APPROVER"` to inspect candidates in creation order. Without `--approver`, this read-only preview assumes the signed-in GitHub account. The dispatcher skips PRs, blocked and review tickets, and malformed tasks even when labelled `agent:ready`. It rechecks permissions, edits and approval history before execution.

Use GitHub’s **Blocked by** relationship for prerequisites. Parent links and references in issue descriptions do not enforce ordering. The dispatcher skips waiting tickets without adding a label and selects the oldest eligible independent ticket. The queue preview lists direct blockers and flags dependency cycles within the repository. Counts precede the full approval checks.

Close prerequisites as **completed** once their changes have merged. The dispatcher checks issue status on the next invocation. It does not independently verify the prerequisite’s merge. If a prerequisite was closed as a duplicate or as not planned, review the link and correct the dependency or issue status. Missing or incomplete dependency data prevents execution.

The dispatcher rechecks prerequisites before execution and merge. If a prerequisite reopens during CI, the dispatcher stops the merge and follows the blocked ticket recovery process below.

- To pause an automatic ticket, apply `agent:blocked` or close the issue. For manually approved tickets, remove `agent:ready`. Approval is checked again before commit, push, PR creation and merge. Withdrawal cannot undo a completed action.
- Reopened issues, withdrawn manual approvals, untrusted renames and edits with an unverified last editor require explicit approval. The trusted account must retain repository write access.
- The local lock and journal under `~/.local/state/sports-quiz-dispatcher/<owner>/<repo>/` support one host. Do not run independent dispatchers against the same queue. Interrupted work resumes first. A lost journal with a running or waiting label requires manual reconciliation.
- A plan limit pauses the queue until a reported Unix reset plus one minute, or after 1, 2, 4 and then 6 hours between attempts. The next `--run` after cooldown retries the same worktree. No background wake-up is installed. A prepaid balance error waits for explicit `--run --retry-now` after replenishment. There is no guaranteed balance preflight. Retry classification depends on CLI error messages.
- Temporary Codex failures retry on subsequent invocations after 5, 15 and 60 minutes. Unknown errors, verification failures or changed approval lead to `agent:blocked`. Transport interruptions leave the journal for the next run. No automatic force pushes or branch deletion.
- For blocked work that cannot resume, inspect the archived JSON reason, branch and worktree first. Preserve useful changes. Resolve any remote branch or PR manually. Move any remaining worktree and rename its branch before starting fresh, then correct the ticket, remove blocked and reapply ready. Existing branches are never overwritten. Completed worktrees are retained for inspection. After merge, use `git worktree list` and `git worktree remove <path>` on a clean worktree when no longer needed.
- `agent:review` means automatic processing ended with an open PR. Resolve failures, conflicts or timeouts on GitHub and merge manually once checks pass. Later runs skip these tickets. Exit codes are 0 for idle, waiting or successful processing, 2 for a blocked or invalid ticket and 1 for operational failure.

References include [GitHub issue events](https://docs.github.com/en/rest/issues/events), [Codex non-interactive mode](https://developers.openai.com/codex/noninteractive/) and [Codex authentication](https://developers.openai.com/codex/auth/).

## Ticket token usage

Run `python3 -B -m scripts.dispatcher --usage` from the repository to read local history without GitHub access or a model call. New PRs include a Codex usage summary. The dispatcher stores per-attempt counters and timestamps in `~/.local/state/sports-quiz-dispatcher/<owner>/<repo>/usage/<issue>.json`. The usage ledger excludes prompts, commands and their output. The command count measures completed shell commands. Dates are UTC.

Reported tokens equal input plus output. Cached tokens are part of input. The second comparison subtracts cached input to highlight fresh context and generation. Neither measure predicts credits or price. Counts cover dispatcher Codex execution only. Retries accumulate under the same issue and checks-only recovery adds no attempt. Unreported turns, including interrupted attempts, can leave incomplete totals. Historical runs before tracking began cannot be reconstructed.

The baseline uses up to 20 previous complete merged issues in the same allowed-file category (frontend, backend, Python, docs or mixed). After five examples, either measure reaching twice its median triggers a high flag. Incomplete issues stay out of the baseline. A flag invites investigation and leaves merge eligibility unchanged.

Review flagged issues alongside their PRs. Check for repeated attempts, large file reads or unnecessary generated changes. Change one instruction or workflow at a time, then compare the next five similar tickets with the previous five. Check retries and blocked outcomes alongside token savings so reduced testing or unfinished work does not look like an improvement.
