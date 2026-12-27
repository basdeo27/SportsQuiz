import { useEffect, useRef, useState } from "react";
import { apiFetch } from "./api";

type Format = { contentType: string; topic: string; schemaVersion: number };
type Budget = { limitMicros: number; usedMicros: number; holdMicros: number; unsettled: boolean };
const usd = (micros: number) => "$" + (micros / 1_000_000).toFixed(2);
type Counts = { subjectCount: number; candidatesPerSubject: number };
type Settings = Counts & { enabled: boolean; time: string; zone: string };
const reviewLabels = { PENDING: "Pending review", IN_PROGRESS: "In progress", REVIEWED: "Reviewed" };
type ReviewStatus = keyof typeof reviewLabels;
type Run = {
  reviewStatus?: ReviewStatus;
  id: string; createdAt: number; format: Format; attempts: number; error?: string;
  status: "QUEUED" | "RUNNING" | "COMPLETED" | "CANCELLED" | "FAILED";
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

  function start({ subjectCount, candidatesPerSubject }: Counts) {
    const counts = { subjectCount, candidatesPerSubject };
    if (live && !window.confirm("Start paid AI research for this batch?")) return;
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
          <p role="status">Insufficient budget for another request today. Retry after midnight.</p>}
      </> : <p>Budget data unavailable. The server still checks each request.</p>}
    </section>}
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
      <BatchForm key={settings.subjectCount + "-" + settings.candidatesPerSubject} settings={settings}
        hints={hints} busy={busy} submit={start} />
    </div> : !failure && <p>Loading settings…</p>}
    <section id="history" className="research-history">
      <div className="ops-title"><h2>Run history</h2><button onClick={() => refresh(n => n + 1)}>↻ Refresh</button></div>
      <p>All formats · Times shown in your local time zone · Active runs refresh every 5 seconds</p>
      <label className="review-filter"><input type="checkbox" checked={pendingOnly}
        onChange={e => setPendingOnly(e.target.checked)} /> Awaiting my review</label>
      {pollError && <p role="alert">{pollError}</p>}
      {runs ? <RunList runs={runs} action={action} busy={busy} pendingOnly={pendingOnly} /> : !pollError && <p>Loading runs…</p>}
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
  const count = Number(subjects) * Number(width);
  return <section>
    <div className="ops-title"><h2>{schedule ? "Daily schedule" : "Run now"}</h2>
      {schedule && <small>{settings.enabled ? "Enabled" : "Disabled"}</small>}
    </div>
    <form className="research-form" onSubmit={e => {
      e.preventDefault();
      submit({ enabled, time, zone: zone.trim(), subjectCount: Number(subjects), candidatesPerSubject: Number(width) });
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
        <label>{hints ? "Athletes" : "Subjects"}<input required type="number" min="1" max="50"
          value={subjects} onChange={e => setSubjects(e.target.value)} /></label>
        <label>{hints ? "Hints per athlete" : "Candidates per subject"}<input required type="number" min="1" max="10"
          value={width} onChange={e => setWidth(e.target.value)} /></label>
      </div>
      <div className="ops-title">
        <small>{hints && "Up to "}{count} {hints ? "hints" : "candidates"} {schedule ? "per day" : "in this batch"}</small>
        <button className={schedule ? "" : "research-start"} disabled={busy}>{schedule ? "Save schedule" : "Queue run"}</button>
      </div>
    </form>
  </section>;
}

export function RunList({ runs, action, busy, pendingOnly }: { pendingOnly?: boolean; runs: Run[]; action: (run: Run) => void; busy: boolean }) {
  if (pendingOnly) {
    runs = runs.filter(r => r.format.contentType === "athlete_hint" && r.candidatesGenerated > 0 && r.reviewStatus !== "REVIEWED");
    if (!runs.length) return <p>No batches awaiting your review.</p>;
  }
  if (!runs.length) return <p>No research runs yet. Queue a batch to get started.</p>;
  return <>{runs.map(run => {
    const retry = ["CANCELLED", "FAILED"].includes(run.status) && run.attempts < 3;
    return <article className="research-run" key={run.id}>
      <div><small>{run.id.startsWith("daily-") ? "Scheduled" : "Manual"} · {formatName(run.format)}</small>
        <p>{new Date(run.createdAt).toLocaleString()} · Attempt {run.attempts}/3</p>
        {run.candidatesGenerated > 0 && <p>Your review · {reviewLabels[run.reviewStatus ?? "PENDING"]}</p>}
        {run.error && <p role="alert">{run.error}</p>}
      </div>
      <div><span>{run.candidatesGenerated} / {run.candidatesExpected} candidates</span>
        <progress aria-label="Candidates saved" max={run.candidatesExpected} value={run.candidatesGenerated} />
        <p>{run.subjectsCompleted} / {run.subjectsRequested} {run.format.contentType === "athlete_hint" ? "athletes" : "subjects"} complete</p>
      </div>
      <small data-status={run.status}>{run.status}</small>
      <div className="run-actions">
        {run.candidatesGenerated > 0 && run.format.contentType === "athlete_hint" &&
          <a href={`/admin?tab=research&review=${encodeURIComponent(run.id)}`}>{run.reviewStatus === "REVIEWED" ? "View review" : "Review hints"}</a>}
        {(active(run) || retry) && <button disabled={busy} onClick={() => action(run)}>{retry ? "Retry" : "Cancel"}</button>}</div>
    </article>;
  })}</>;
}

type Hint = { index: number; athleteId: string; text: string; source?: string };
type Batch = Pick<Run, "id" | "createdAt" | "format" | "status"> & {
  subjects: { id: string; name: string }[];
  candidates: Hint[];
};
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
        const latest = runs.filter(r => r.status === "COMPLETED" && r.candidatesGenerated > 0 &&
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

  const players = batch?.subjects.filter(s => batch.candidates.some(h => h.athleteId === s.id)) ?? [];
  const current = players[player];
  const hints = batch?.candidates.filter(h => h.athleteId === current?.id) ?? [];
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
        {hints.some(h => h.text.startsWith("Mock candidate ")) &&
          <p className="mock">Mock batch · These placeholders let you test voting. No live research was used for them.</p>}
      </section>
      <section>
        <h2>{current.name} · {hints.length} {hints.length === 1 ? "hint" : "hints"}</h2>
        <p>{submitted ? "Your submitted votes count toward approval. Reopen the batch to make changes." :
          "Votes save as drafts. Only submitted reviews count toward approval."}</p>
        {hints.map(hint => <HintReview key={hint.index} hint={hint} review={sheet.results[hint.index]}
          saving={saving} submitted={submitted} vote={choice => save(hint.index, choice)} />)}
      </section>
      <section className="review-submit">
        <div className="ops-title">
          <h2>Entire batch · {reviewLabels[sheet.status]}</h2>
          <button className="research-start" disabled={saving || !!saveError || batch.status !== "COMPLETED"}
            onClick={() => save()}>{submitted ? "Reopen review" : "Submit review"}</button>
        </div>
        <p role="status">{saving ? "Saving…" : submitted ? "Review submitted. Nothing has been published." :
          batch.status !== "COMPLETED" ? "You can save drafts now. Once the run completes, refresh this page to submit." :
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
    <p>{hint.text}</p>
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
