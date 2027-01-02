import { useEffect, useRef, useState } from "react";
import { CostReport, type Metrics } from "./features/research/CostReport";
import { categories, usd } from "./features/research/labels";
import { apiFetch } from "./api";

type Format = { contentType: string; topic: string; schemaVersion: number };
type Budget = { limitMicros: number; usedMicros: number; holdMicros: number; unsettled: boolean };
type Plan = Record<string, number>;
type Counts = { categories?: Plan; missingOnly?: boolean; athleteId?: string; subjectCount: number; candidatesPerSubject: number };
type Settings = Counts & { enabled: boolean; time: string; zone: string };
const reviewLabels = { PENDING: "Pending review", IN_PROGRESS: "In progress", REVIEWED: "Reviewed" };
type ReviewStatus = keyof typeof reviewLabels;
type Run = {
  reviewStatus?: ReviewStatus;
  id: string; createdAt: number; format: Format; attempts: number; error?: string;
  status: "QUEUED" | "RUNNING" | "COMPLETED" | "CANCELLED" | "FAILED" | "STOPPED";
  candidatesGenerated: number; candidatesExpected: number; subjectsCompleted: number; subjectsRequested: number;
};
const formatName = (f: Format) => (f.topic === "all" ? "All leagues" : f.topic.toUpperCase()) + " · " + (f.contentType === "athlete_hint"
  ? "Athlete hints" : f.contentType.replace(/_/g, " "));
const active = (r: Run) => r.status === "QUEUED" || r.status === "RUNNING";
const message = (e: unknown) => e instanceof Error ? e.message : "Request failed.";

async function request<T>(url: string, init: RequestInit = {}): Promise<T> {
  const response = await apiFetch(url, init);
  if (response.status === 401) throw new Error("Sign in on the quiz homepage to manage research.");
  if (response.status === 403) throw new Error("Administrator access required.");
  if (response.status >= 500) throw new Error("Research is temporarily unavailable. Please try again.");
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Error(detail?.message || (response.status === 404
      ? "Research unavailable. Check that QUIZ_RESEARCH_ENABLED is true on the server."
      : "Research request failed. Try again."));
  }
  return response.json();
}

export function Research({ base }: { base: string }) {
  const root = base + "/v0/admin/research";
  const review = new URLSearchParams(location.search).get("review");
  return review ? <ReviewRun root={root} id={review} /> : <ResearchHome root={root} />;
}

function ResearchHome({ root }: { root: string }) {
  const [config, setConfig] = useState<{ formats: Format[]; live: boolean }>();
  const [index, setIndex] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal };
    Promise.all([request<Format[]>(root + "/formats", options), request<{live: boolean}>(root + "/mode", options)])
      .then(([formats, mode]) => {
        const mixed = formats.findIndex(f => f.contentType === "athlete_hint" && f.topic === "all");
        if (mixed > 0) formats.unshift(...formats.splice(mixed, 1));
        setConfig({ formats, live: mode.live });
      })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [root]);
  return <>
    <div className="ops-title"><h1>Research</h1>
      {config && <div className="research-tools">
        <small className={config.live ? "live" : "mock"}>{config.live ? "Live AI · paid" : "Mock · offline"}</small>
        <select aria-label="Research format" value={index} onChange={e => setIndex(Number(e.target.value))}>
          {config.formats.map((f, i) => <option key={i} value={i}>{formatName(f)} · v{f.schemaVersion}</option>)}
        </select>
      </div>}
    </div>
    {config && <ResearchAnalytics root={root} />}
    {config?.formats[index] ? <Management key={index} root={root} format={config.formats[index]} live={config.live} /> :
      <section role="status">{error || (config ? "No formats registered." : "Loading research…")} <a href="/">Back to quiz</a></section>}
  </>;
}

function Management({ root, format, live }: { root: string; format: Format; live: boolean }) {
  const settingsUrl = root + "/settings?" + new URLSearchParams({ ...format, schemaVersion: String(format.schemaVersion) });
  const [settings, setSettings] = useState<Settings>();
  const [pendingOnly, setPendingOnly] = useState(false);
  const [budget, setBudget] = useState<Budget>();
  const [runs, setRuns] = useState<Run[]>();
  const historyLoaded = runs !== undefined;
  useEffect(() => {
    if (!historyLoaded) return;
    const target = location.hash.slice(1);
    if (target === "history" || target.startsWith("daily-")) {
      (document.getElementById(target) ?? document.getElementById("history"))?.scrollIntoView({ block: "center" });
    }
  }, [historyLoaded]);
  const [revision, refresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState("");
  const [pollError, setPollError] = useState("");
  const pending = useRef<{ key: string; requestId: string }>();
  const hints = format.contentType === "athlete_hint";

  useEffect(() => {
    const controller = new AbortController();
    request<Settings>(settingsUrl, { signal: controller.signal }).then(setSettings)
      .catch(e => { if (!controller.signal.aborted) setFailure(message(e)); });
    return () => controller.abort();
  }, [settingsUrl]);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number;
    async function load() {
      let delay = 30000;
      try {
        const options = { signal: controller.signal };
        const [history, balance] = await Promise.all([
          request<Run[]>(root + "/runs", options),
          live ? request<Budget>(root + "/budget", options).catch(() => undefined) : undefined
        ]);
        if (controller.signal.aborted) return;
        setBudget(balance);
        setRuns(history);
        setPollError("");
        if (history.some(active)) delay = 5000;
      } catch (e) {
        if (!controller.signal.aborted) setPollError(message(e));
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(load, delay);
      }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [root, revision, live]);

  async function change(url: string, success: string, body?: object, save = false) {
    setBusy(true);
    setFailure("");
    setNotice("");
    try {
      const result = await request<Settings | Run>(url, {
        method: save ? "PUT" : "POST",
        ...(body && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      });
      if ("enabled" in result) setSettings(result);
      if (url === root + "/runs") pending.current = undefined;
      setNotice(success);
      refresh(n => n + 1);
    } catch (e) { setFailure(message(e)); }
    finally { setBusy(false); }
  }

  function start({ subjectCount, candidatesPerSubject, categories, missingOnly, athleteId }: Counts) {
    const counts = { subjectCount, candidatesPerSubject, categories, missingOnly, athleteId };
    if (live && !window.confirm("Start paid research? The batch can spend from future daily budgets until complete or cancelled.")) return;
    const key = JSON.stringify(counts);
    if (pending.current?.key !== key) pending.current = { key, requestId: crypto.randomUUID() };
    void change(root + "/runs", "Manual run submitted.", { ...counts, format, requestId: pending.current.requestId });
  }

  function action(run: Run) {
    const cancel = active(run);
    if (cancel && !window.confirm("Cancel this run? Saved candidates will be kept.")) return;
    if (!cancel && live && !window.confirm("Retry this run using paid AI research?")) return;
    void change(root + "/runs/" + encodeURIComponent(run.id) + (cancel ? "/cancel" : "/retry"),
      cancel ? "Run cancelled." : "Retry queued.");
  }

  return <>
    {live && <section aria-label="Daily research budget">
      <h2>Daily research budget</h2>
      {budget ? <>
        <p><b>{usd(budget.usedMicros)} of {usd(budget.limitMicros)} USD</b> used or reserved across all leagues · Resets at midnight in Toronto</p>
        <p>Each paid request needs {usd(budget.holdMicros)} available. Unused funds are released when usage is confirmed.</p>
        {budget.unsettled && <p>Waiting for usage data. Unconfirmed charges stay reserved for today.</p>}
        {!budget.unsettled && budget.limitMicros - budget.usedMicros < budget.holdMicros &&
          <p role="status">Insufficient budget for another request today. Queued work resumes automatically after midnight.</p>}
      </> : <p>Budget data unavailable. The server still checks each request.</p>}
    </section>}
    {hints && <p>Each dossier can use multiple searches. Work pauses at the daily budget and continues after midnight Toronto time. Review sources and media before use.</p>}
    {hints && <Library root={root} format={format} start={start} busy={busy} />}
    {hints && <p>All-stars first. Other players unlock once every all-star across all five leagues has five approved hints.
      Batches may be smaller when fewer players qualify.
      {format.topic === "all" && " The athlete count is shared across NHL, NBA, MLB, NFL and EPL."}</p>}
    {failure && <p role="alert">{failure} {!settings && <a href={location.href}>Reload</a>}</p>}
    {notice && <p role="status">{notice}</p>}
    {settings ? <div className="ops-grid">
      <BatchForm settings={settings} hints={hints} busy={busy} schedule submit={value => {
        if (live && value.enabled && !window.confirm("Enable daily paid research? A run may start immediately if today's time has passed.")) return;
        void change(settingsUrl, "Schedule saved.", value, true);
      }} />
      <BatchForm key={JSON.stringify(settings)} settings={settings}
        hints={hints} busy={busy} submit={start} />
    </div> : !failure && <p>Loading settings…</p>}
    <section id="history" className="research-history">
      <div className="ops-title"><h2>Run history</h2><button onClick={() => refresh(n => n + 1)}>↻ Refresh</button></div>
      <p>All formats · Times shown in your local time zone · Active runs refresh every 5 seconds</p>
      <label className="review-filter"><input type="checkbox" checked={pendingOnly}
        onChange={e => setPendingOnly(e.target.checked)} /> Awaiting my review</label>
      {pollError && <p role="alert">{pollError}</p>}
      {runs ? <RunList root={root} runs={runs} action={action} busy={busy} pendingOnly={pendingOnly} /> : !pollError && <p>Loading runs…</p>}
    </section>
  </>;
}

export function BatchForm({ settings, hints, busy, schedule = false, submit }: {
  settings: Settings; hints: boolean; busy: boolean; schedule?: boolean; submit: (settings: Settings) => void;
}) {
  const [subjects, setSubjects] = useState(String(settings.subjectCount));
  const [width, setWidth] = useState(String(settings.candidatesPerSubject));
  const [enabled, setEnabled] = useState(settings.enabled);
  const [time, setTime] = useState(settings.time);
  const [zone, setZone] = useState(settings.zone);
  const initial = settings.categories ?? standard;
  const [preset, setPreset] = useState(planName(initial));
  const [plan, setPlan] = useState<Plan>(initial);
  const [missingOnly, setMissingOnly] = useState(settings.missingOnly ?? true);
  const total = hints ? Object.values(plan).reduce((sum, n) => sum + n, 0) : Number(width);
  const count = Number(subjects) * total;
  const limit = hints ? Math.min(50, Math.floor(500 / Math.max(total, 1))) : 50;
  return <section>
    <div className="ops-title"><h2>{schedule ? "Daily schedule" : "Run now"}</h2>
      {schedule && <small>{settings.enabled ? "Enabled" : "Disabled"}</small>}
    </div>
    <form className="research-form" onSubmit={e => {
      e.preventDefault();
      submit({ enabled, time, zone: zone.trim(), subjectCount: Number(subjects), candidatesPerSubject: total,
        ...(hints && { categories: plan, missingOnly }) });
    }}>
      {schedule ? <>
        <label className="research-check"><input type="checkbox" checked={enabled}
          onChange={e => setEnabled(e.target.checked)} /> Run automatically each day</label>
        <div className="research-fields">
          <label>Start time<input required type="time" value={time} onChange={e => setTime(e.target.value)} /></label>
          <label>Time zone<input required list="research-zones" value={zone} onChange={e => setZone(e.target.value)} /></label>
          <datalist id="research-zones">{["America/Toronto", "America/Vancouver", "America/Chicago", "Europe/London", "UTC"]
            .map(z => <option key={z} value={z} />)}</datalist>
        </div>
      </> : <p>Queue an extra batch using these quantities. Your daily schedule stays unchanged.</p>}
      <div className="research-fields">
        <label>{hints ? "Athletes" : "Subjects"}<input required type="number" min="1" max={limit}
          value={subjects} onChange={e => setSubjects(e.target.value)} /></label>
        {hints ? <label>Research preset<select value={preset} onChange={e => {
          setPreset(e.target.value);
          if (e.target.value !== "Custom") setPlan(e.target.value === "Quick" ? quick : standard);
        }}>
          <option value="Standard">Standard · 31</option><option value="Quick">Quick · 11</option>
          <option>Custom</option>
        </select></label> : <label>Candidates per subject<input required type="number" min="1" max="10"
          value={width} onChange={e => setWidth(e.target.value)} /></label>}
      </div>
      {hints && <>
        {schedule && !settings.categories && settings.enabled &&
          <p>Active schedule uses {settings.candidatesPerSubject} legacy hints per athlete until you save a preset.</p>}
        <details className="research-group" key={preset} open={preset === "Custom"}>
          <summary>{total} options per athlete · Category breakdown</summary>
          <div className="research-fields">{Object.entries(categories).map(([key, title]) =>
            <label key={key}>{title}<input type="number" min="0" max="5" required disabled={preset !== "Custom"}
              value={plan[key] ?? 0} onChange={e => setPlan({ ...plan, [key]: Number(e.target.value) })} /></label>)}</div>
        </details>
        <label className="research-check"><input type="checkbox" checked={missingOnly}
          onChange={e => setMissingOnly(e.target.checked)} />Only fill gaps in approved categories</label>
        <p>Approved options count toward each target when enabled. Maximum {limit} athletes at these quantities.</p>
        {(!total || count > 500) && <p role="alert">Choose at least one option and at most 500 per batch.</p>}
      </>}
      <div className="ops-title">
        <small>{hints && "Up to "}{count} {hints ? "hints" : "candidates"} {schedule ? "per day" : "in this batch"}</small>
        <button className={schedule ? "" : "research-start"} disabled={busy || !total || count > 500}>{schedule ? "Save schedule" : "Queue run"}</button>
      </div>
    </form>
  </section>;
}

const readyForReview = (status: Run["status"]) => status === "COMPLETED" || status === "STOPPED";

function StopAndReview({ root, id, disabled }: { root: string; id: string; disabled: boolean }) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  async function stop() {
    if (pending || !window.confirm("End this run permanently and review all saved hints? Draft votes will be kept. A request already underway may still be billed. Other runs and schedules are unchanged.")) return;
    setPending(true);
    setError("");
    try {
      await request<Run>(root + "/runs/" + encodeURIComponent(id) + "/stop", { method: "POST" });
      // Reload the final checkpoint, including any hints saved since the last poll.
      location.assign("/admin?tab=research&review=" + encodeURIComponent(id));
    } catch (e) {
      setError(message(e));
      setPending(false);
    }
  }
  return <>
    <button className="research-start" disabled={disabled || pending} onClick={stop}>
      {pending ? "Stopping…" : "Stop and review"}
    </button>
    {error && <p role="alert">{error}</p>}
  </>;
}

export function RunList({ root, runs, action, busy, pendingOnly }: { root: string; pendingOnly?: boolean; runs: Run[]; action: (run: Run) => void; busy: boolean }) {
  if (pendingOnly) {
    runs = runs.filter(r => r.format.contentType === "athlete_hint" && r.candidatesGenerated > 0 && r.reviewStatus !== "REVIEWED");
    if (!runs.length) return <p>No batches awaiting your review.</p>;
  }
  if (!runs.length) return <p>No research runs yet. Queue a batch to get started.</p>;
  return <>{runs.map(run => {
    const retry = ["CANCELLED", "FAILED"].includes(run.status) && run.attempts < 3;
    return <article className="research-run" id={run.id} key={run.id}>
      <div><small>{run.id.startsWith("daily-") ? "Scheduled" : "Manual"} · {formatName(run.format)}</small>
        <p>{new Date(run.createdAt).toLocaleString()} · Attempt {run.attempts}/3</p>
        {run.candidatesGenerated > 0 && <p>Your review · {reviewLabels[run.reviewStatus ?? "PENDING"]}</p>}
        {run.error && <p role="alert">{run.error}</p>}
      </div>
      <div><span>{run.candidatesGenerated} / {run.candidatesExpected} candidates</span>
        <progress aria-label="Candidates saved" max={run.candidatesExpected} value={run.candidatesGenerated} />
        {run.status === "COMPLETED" && run.candidatesGenerated < run.candidatesExpected &&
          <p>Partial coverage · {run.candidatesExpected - run.candidatesGenerated} unsupported hints omitted</p>}
        <p>{run.subjectsCompleted} / {run.subjectsRequested} {run.format.contentType === "athlete_hint" ? "athletes" : "subjects"} complete</p>
      </div>
      <small data-status={run.status}>{run.status}</small>
      <div className="run-actions">
        {run.candidatesGenerated > 0 && run.format.contentType === "athlete_hint" &&
          <a href={`/admin?tab=research&review=${encodeURIComponent(run.id)}`}>{run.reviewStatus === "REVIEWED" ? "View review" : "Review hints"}</a>}
        {run.format.contentType === "athlete_hint" && run.candidatesGenerated > 0 && !readyForReview(run.status) &&
          <StopAndReview root={root} id={run.id} disabled={busy} />}
        {(active(run) || retry) && <button disabled={busy} onClick={() => action(run)}>{retry ? "Retry" : "Cancel"}</button>}</div>
    </article>;
  })}</>;
}

export const quick: Plan = Object.fromEntries(Object.keys(categories).map(k => [k, 1]));
export const standard: Plan = { ...quick, quote_about: 5, quote_by: 5, moment: 5, image: 5, story: 5 };
function planName(plan: Plan) {
  const matches = (target: Plan) => Object.keys(categories).every(k => plan[k] === target[k]);
  return matches(standard) ? "Standard" : matches(quick) ? "Quick" : "Custom";
}
const media: Record<string, string> = { image: "Image needed", social: "Recreation needed", moment: "Audio needed" };
type Hint = { difficulty?: string; index: number; athleteId: string; text: string; source?: string; category?: keyof typeof categories; note?: string };
type Batch = Pick<Run, "id" | "createdAt" | "format" | "status"> & {
  subjects: { id: string; name: string }[];
  candidates: Hint[];
  plans?: Record<string, Plan>;
  shortfalls?: Record<string, number>;
};
function markdownText(value: string) {
  return value.replace(/\s+/g, " ").replace(/[\\`*_\[\]<>]/g, "\\$&");
}

export function researchMarkdown(batch: Batch) {
  const lines = ["# Athlete quiz hint ideas", "", "Research drafts for editorial review. Check sources and media rights before use.", ""];
  batch.subjects.forEach((player, i) => {
    const hints = batch.candidates.filter(h => h.athleteId === player.id);
    lines.push(`## ${String(i + 1).padStart(2, "0")}. ${markdownText(player.name)} — ${markdownText(player.id)}`, "");
    const groups = [...Object.entries(categories), ["legacy", "Earlier hints"]];
    groups.forEach(([key, title], j) => {
      const options = hints.filter(h => (h.category ?? "legacy") === key);
      if (!options.length && key === "legacy") return;
      lines.push(`### ${j + 1}. ${title}`, "");
      if (!options.length) lines.push("_No sourced option saved._", "");
      for (const h of options) {
        lines.push(`- **[Hint: _]** ${markdownText(h.text)}`);
        if (h.difficulty) lines.push("  - Difficulty · " + h.difficulty);
        if (h.category && media[h.category]) lines.push("  - Asset · " + media[h.category]);
        if (h.note) lines.push(`  - **Editor note:** ${markdownText(h.note)}`);
        if (h.source?.startsWith("https://")) lines.push(`  - [Source](<${h.source.replace(/</g, "%3C").replace(/>/g, "%3E")}>)`);
        lines.push("");
      }
    });
  });
  return lines.join("\n");
}

function downloadResearch(batch: Batch) {
  const href = URL.createObjectURL(new Blob([researchMarkdown(batch)], { type: "text/markdown;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = href;
  link.download = `athlete-hint-ideas-${batch.id}.md`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

type Vote = "UP" | "DOWN";
type Review = {
  myVote: Vote | null; up: number; down: number; approved: boolean;
  approvalPercent: number; minimumResponses: number;
};

type BatchReview = { status: ReviewStatus; results: Review[] };

function ReviewRun({ root, id }: { root: string; id: string }) {
  const [batch, setBatch] = useState<Batch>();
  const [error, setError] = useState("");
  const [sheet, setSheet] = useState<BatchReview>();
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [player, setPlayer] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal };
    async function load() {
      let selected = id;
      if (id === "latest") {
        const runs = await request<Run[]>(root + "/runs", options);
        const latest = runs.filter(r => readyForReview(r.status) && r.candidatesGenerated > 0 &&
          r.format.contentType === "athlete_hint").sort((a, b) => b.createdAt - a.createdAt)[0];
        if (!latest) throw new Error("No completed hint batches found. Check run history for partial results.");
        selected = latest.id;
      }
      const result = await request<Batch>(root + "/runs/" + encodeURIComponent(selected), options);
      if (result.format.contentType !== "athlete_hint" || !result.candidates.length)
        throw new Error("This batch has no saved hints to review.");
      const review = await request<BatchReview>(root + "/runs/" + encodeURIComponent(result.id) + "/review", options);
      if (!controller.signal.aborted) {
        setSheet(review);
        setBatch(result);
      }
    }
    load().catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [root, id]);

  const submitted = sheet?.status === "REVIEWED";
  const unanswered = sheet?.results.filter(r => !r.myVote).length ?? 0;
  const runUrl = root + "/runs/" + encodeURIComponent(batch?.id ?? "");

  async function save(index?: number, choice?: Vote) {
    if (!sheet || saving) return;
    if (index === undefined && !window.confirm(submitted
      ? "Reopen this whole batch? Your votes will stop counting until you resubmit."
      : `Submit your review of all ${sheet.results.length} hints across the entire batch? ${unanswered} unanswered hints will count as rejections.`)) return;
    setSaving(true);
    setSaveError("");
    try {
      if (index === undefined) {
        setSheet(await request<BatchReview>(runUrl + "/review/" + (submitted ? "reopen" : "submit"), { method: "POST" }));
      } else {
        const result = await request<Review>(runUrl + "/candidates/" + index + "/review", {
          method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ vote: choice })
        });
        setSheet({ status: "IN_PROGRESS", results: sheet.results.map((r, i) => i === index ? result : r) });
      }
    } catch (e) { setSaveError(message(e)); }
    finally { setSaving(false); }
  }

  const players = batch?.status === "STOPPED"
    ? batch.subjects.filter(p => batch.candidates.some(h => h.athleteId === p.id))
    : batch?.subjects ?? [];
  const current = players[player];
  const hints = batch?.candidates.filter(h => h.athleteId === current?.id) ?? [];
  const plan = batch?.plans?.[current?.id] ?? {};
  const groups = [...Object.entries(categories), ["legacy", "Earlier hints"]].map(([key, title]) => ({
    key, title, options: hints.filter(h => (h.category ?? "legacy") === key)
  })).filter(g => g.options.length || plan[g.key]);
  const reviewed = groups.filter(g => g.options.length && g.options.every(h => sheet?.results[h.index]?.myVote)).length;
  return <>
    <div className="ops-title"><h1>Review hints</h1><a href="/admin?tab=research#history">Back to run history</a></div>
    {error ? <p role="alert">{error}</p> : batch && current && sheet ? <>
      <section className="review-picker">
        <small>{formatName(batch.format)} · {new Date(batch.createdAt).toLocaleString()} · {batch.status}</small>
        <div className="ops-title">
          <label>Player {player + 1} of {players.length}
            <select value={player} onChange={e => setPlayer(Number(e.target.value))}>
              {players.map((p, i) => <option key={p.id} value={i}>
                {batch.format.topic === "all" ? p.id.split(":")[0].toUpperCase() + " · " : ""}{p.name}
              </option>)}
            </select>
          </label>
          <div><button disabled={!player} onClick={() => setPlayer(player - 1)}>← Previous</button>
            <button disabled={player === players.length - 1} onClick={() => setPlayer(player + 1)}>Next player →</button></div>
        </div>
        {batch.status === "STOPPED" && <p>Stopped early · Reviewing {batch.candidates.length} saved hints. This run will not resume.</p>}
        <button type="button" onClick={() => downloadResearch(batch)}>Download batch as Markdown</button>
        {batch.shortfalls && Object.keys(batch.shortfalls).length > 0 &&
          <p>Fewer sourced hints than requested for {batch.subjects.filter(p => batch.shortfalls?.[p.id])
            .map(p => p.name + " (" + batch.shortfalls?.[p.id] + " missing)").join(", ")}.</p>}
        {hints.some(h => h.text.startsWith("Mock candidate ")) &&
          <p className="mock">Mock batch · These placeholders let you test voting. No live research was used for them.</p>}
      </section>
      <section>
        <h2>{current.name} · {hints.length} {hints.length === 1 ? "hint" : "hints"}</h2>
        <p>{submitted ? "Your submitted votes count toward approval. Reopen the batch to make changes." :
          "Votes save as drafts. Only submitted reviews count toward approval."}</p>
        <p>{reviewed} / {groups.length} categories reviewed · {hints.length} / {Object.values(plan).reduce((a,b) => a+b,0) || hints.length} options saved</p>
        {groups.map(({key, title, options}) => <details className="research-group" key={current.id + key}>
          <summary>{title} · {options.length} / {plan[key] ?? options.length} available · {options.filter(h => sheet.results[h.index]?.approved).length} approved · {options.filter(h => sheet.results[h.index]?.myVote).length} rated</summary>
          {!options.length && <p>No sourced options saved yet.</p>}
          {options.map(hint => <HintReview key={hint.index} hint={hint} review={sheet.results[hint.index]}
            saving={saving} submitted={submitted} vote={choice => save(hint.index, choice)} />)}
        </details>)}
      </section>
      <section className="review-submit">
        <div className="ops-title">
          <h2>Entire batch · {reviewLabels[sheet.status]}</h2>
          {!readyForReview(batch.status) && <StopAndReview root={root} id={batch.id} disabled={saving} />}
          <button className="research-start" disabled={saving || !!saveError || !readyForReview(batch.status)}
            onClick={() => save()}>{submitted ? "Reopen review" : "Submit review"}</button>
        </div>
        <p role="status">{saving ? "Saving…" : submitted ? "Review submitted. Nothing has been published." :
          !readyForReview(batch.status) ? "Votes save as drafts. Stop and review to submit the saved hints now, or refresh after the run finishes." :
          `${sheet.results.length - unanswered} of ${sheet.results.length} hints rated across all players. Submitting rejects the remaining ${unanswered}.`}</p>
        {saveError && <p role="alert">{saveError} <button onClick={() => location.reload()}>Reload</button></p>}
      </section>
    </> : <p role="status">Loading saved hints…</p>}
  </>;
}

export function HintReview({ hint, review, saving, vote, submitted }: {
  hint: Hint; review: Review; saving: boolean; submitted: boolean; vote: (choice: Vote) => void;
}) {
  return <article className="review-hint">
    {hint.category && <small>{[categories[hint.category], hint.difficulty, media[hint.category]].filter(Boolean).join(" · ")}</small>}
    <p>{hint.text}</p>
    {hint.note && <p><b>Editor note</b> · {hint.note}</p>}
    {hint.source?.startsWith("https://") && <a href={hint.source} target="_blank" rel="noopener noreferrer">View source ↗</a>}
    {review && <VoteControls review={review} saving={saving} vote={vote} submitted={submitted} />}
  </article>;
}

export function VoteControls({ review, saving, vote, submitted }: { submitted?: boolean; review: Review; saving: boolean; vote: (choice: Vote) => void }) {
  const total = review.up + review.down;
  return <div className="ops-title">
    <div>
      <button disabled={saving || submitted} aria-pressed={review.myVote === "UP"} onClick={() => vote("UP")}>👍 Approve</button>
      <button disabled={saving || submitted} aria-pressed={review.myVote === "DOWN"} onClick={() => vote("DOWN")}>👎 Reject</button>
    </div>
    <p>
      <small className={review.approved ? "mock" : ""}>{review.approved ? "Approved" :
        total < review.minimumResponses ? "Pending" : "Not approved"}</small>
      {total > 0 && <> · {review.up}/{total} in favour ({Math.floor(100 * review.up / total)}%)</>}
      {!review.myVote ? " · Awaiting your vote" : !submitted && " · Draft saved"}
    </p>
  </div>;
}

type Approved = { key: string; name: string; runId: string; hint: Hint };
const optionId = (item: Approved) => item.runId + "/" + item.hint.index;

function Library({ root, format, start, busy }: {
  root: string; format: Format; start: (counts: Counts) => void; busy: boolean;
}) {
  const [items, setItems] = useState<Approved[]>();
  const [selected, select] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  async function load() {
    setLoading(true);
    setError("");
    try {
      const all = await request<Approved[]>(root + "/library");
      setItems(all.filter(a => format.topic === "all" || a.key.startsWith(format.topic + ":")));
    } catch (e) { setError(message(e)); }
    finally { setLoading(false); }
  }
  const players = Array.from(new Map(items?.map(a => [a.key, a.name]))).sort((a,b) => a[1].localeCompare(b[1]));
  const key = players.find(([k]) => k === selected)?.[0] ?? players[0]?.[0];
  const options = items?.filter(item => item.key === key) ?? [];
  return <section className="research-library">
    <div className="ops-title"><h2>Approved library</h2>
      <button disabled={loading} onClick={load}>{loading ? "Loading…" : items ? "Refresh library" : "Browse approved hints"}</button>
    </div>
    {error && <p role="alert">{error}</p>}
    {!items ? <p>Build a five-hint draft from approved options across batches.</p> :
      !options.length ? <p>No approved hints in this selection yet.</p> : <>
      <label>Athlete <select value={key} onChange={e => select(e.target.value)}>
        {players.map(([id, name]) => <option value={id} key={id}>{name} · {id.split(":")[0].toUpperCase()}</option>)}
      </select></label>
      <Builder key={key} options={options} busy={busy} fill={() => start({
        athleteId: format.topic === "all" ? key : key.slice(key.indexOf(":") + 1),
        categories: standard, subjectCount: 1, candidatesPerSubject: 31, missingOnly: true
      })} />
    </>}
  </section>;
}

export function Builder({ options, busy, fill }: { options: Approved[]; busy: boolean; fill: () => void }) {
  const [chosen, setChosen] = useState<string[]>([]);
  const draft = chosen.map(id => options.find(o => optionId(o) === id)).filter((x): x is Approved => !!x);
  const ids = draft.map(optionId);
  const missing = Object.entries(standard).reduce((n, [key, count]) =>
    n + Math.max(0, count - options.filter(o => o.hint.category === key).length), 0);
  function move(i: number, delta: number) {
    const next = ids.slice();
    [next[i], next[i + delta]] = [ids[i + delta], ids[i]];
    setChosen(next);
  }
  function download() {
    const content = { athlete: options[0].key, name: options[0].name, status: "Editorial draft",
      selections: draft.map(({ runId, hint }, i) => ({ position: i + 1, runId, hint })) };
    const href = URL.createObjectURL(new Blob([JSON.stringify(content, null, 2)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = href;
    link.download = "quiz-draft-" + content.athlete.replace(":", "-") + ".json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(href), 1000);
  }
  return <>
    <div className="ops-title"><p>{options.length} approved · {missing} gaps against Standard</p>
      {missing > 0 && <button disabled={busy} onClick={fill}>Research missing options</button>}</div>
    <h3>Quiz builder · {draft.length}/5</h3>
    <p>Order from hardest to easiest. Download before switching athletes or leaving. Drafts include private notes and do not publish a quiz.</p>
    <ol>{draft.map((item, i) => <li key={optionId(item)}>
      <p>{item.hint.text}</p>
      <button disabled={!i} onClick={() => move(i, -1)}>Earlier</button>
      <button disabled={i === draft.length - 1} onClick={() => move(i, 1)}>Later</button>
      <button onClick={() => setChosen(ids.filter(id => id !== optionId(item)))}>Remove</button>
    </li>)}</ol>
    <button className="research-start" disabled={draft.length !== 5} onClick={download}>Download editorial draft</button>
    {[...Object.entries(categories), ["legacy", "Earlier hints"]].map(([key, title]) => {
      const group = options.filter(o => (o.hint.category ?? "legacy") === key);
      if (!group.length && key === "legacy") return null;
      return <details className="research-group" key={key}>
        <summary>{title} · {group.length} approved</summary>
        {group.map(item => <article className="review-hint" key={optionId(item)}>
          <small>{[item.hint.difficulty, media[key]].filter(Boolean).join(" · ")}</small>
          <p>{item.hint.text}</p><p>{item.hint.note}</p>
          {item.hint.source?.startsWith("https://") && <a href={item.hint.source} target="_blank" rel="noopener noreferrer">Source ↗ </a>}
          <button disabled={ids.length >= 5 || ids.includes(optionId(item))}
            onClick={() => setChosen([...ids, optionId(item)])}>{ids.includes(optionId(item)) ? "Selected" : "Add to draft"}</button>
        </article>)}
      </details>;
    })}
  </>;
}

function ResearchAnalytics({ root }: { root: string }) {
  const [days, setDays] = useState("30");
  const [through, setThrough] = useState("");
  const [rows, setRows] = useState<Metrics[]>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  async function load() {
    setLoading(true);
    setError("");
    const params = new URLSearchParams({ days });
    if (through) params.set("through", through);
    try { setRows(await request<Metrics[]>(root + "/analytics?" + params)); }
    catch (e) { setRows(undefined); setError(message(e)); }
    finally { setLoading(false); }
  }
  return <section className="research-costs">
    <div className="ops-title"><h2>Research performance</h2><small>All leagues · Paid runs</small></div>
    <form className="research-tools" onSubmit={e => { e.preventDefault(); void load(); }}>
      <label>Period <select value={days} disabled={loading} onChange={e => { setDays(e.target.value); setRows(undefined); }}>
        {[7, 30, 90].map(n => <option key={n} value={n}>{n} days</option>)}
      </select></label>
      <label>Ending <input type="date" disabled={loading} value={through}
        onChange={e => { setThrough(e.target.value); setRows(undefined); }} /> {through ? "" : "Today"}</label>
      <button disabled={loading}>{loading ? "Loading…" : rows ? "Refresh report" : "View report"}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {rows && <CostReport rows={rows} />}
  </section>;
}
