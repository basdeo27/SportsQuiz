import { useEffect, useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch, API_BASE_URL, API_ROOT } from "./api";
import { Research } from "./Research";
import { SiteBrand } from "./SiteBrand";
import { accessState, AdminNotice, type AccessState } from "./AdminAccess";
import { ApiPerformance, chartMetrics, type Audience, type Traffic } from "./features/monitoring/ApiPerformance";
import "./admin.css";

type Counts = Record<string, number>;
type Dashboard = { zone: string; traffic?: Traffic; periods: { label: string; counts: Counts; traffic?: Traffic }[] };
const modes = ["LOGO", "FACE", "DAILY_RANKED", "DAILY_PRACTICE"];
const titles = ["Logo", "Face", "Daily ranked", "Daily practice"];
const number = (n: number) => n.toLocaleString("en-US", { maximumFractionDigits: 1 });
const average = (n: number, d: number, unit = "") => d ? number(n / d) + unit : "—";
const completed = (c: Counts) => modes.reduce((sum, key) => sum + (c[key] || 0), 0);

export function Admin() {
  const research = new URLSearchParams(location.search).get("tab") === "research";
  const [access, setAccess] = useState<AccessState>("checking");
  useEffect(() => {
    let controller: AbortController;
    function clear() {
      controller?.abort();
      setAccess("checking");
    }
    async function check() {
      clear();
      controller = new AbortController();
      const { signal } = controller;
      try {
        const response = await apiFetch(API_BASE_URL + "/monitoring/admin-access", { signal });
        const info = response.ok ? await response.json() : null;
        if (!signal.aborted) setAccess(accessState(response.status, research, info?.researchEnabled));
      } catch {
        if (!signal.aborted) setAccess("unavailable");
      }
    }
    const restore = (event: PageTransitionEvent) => { if (event.persisted) void check(); };
    void check();
    window.addEventListener("pagehide", clear);
    window.addEventListener("pageshow", restore);
    return () => {
      controller.abort();
      window.removeEventListener("pagehide", clear);
      window.removeEventListener("pageshow", restore);
    };
  }, [research]);
  useEffect(() => {
    document.title = (research ? "Research" : "Site overview") + " · funsportsquiz.com";
  }, [research]);
  return <main className="ops">
    <header><SiteBrand /><small>ADMINISTRATION</small></header>
    {(access === "allowed" || access === "disabled") && <nav aria-label="Administration">
      <a href="/admin" aria-current={!research ? "page" : undefined}>Site overview</a>
      <a href="/admin?tab=research" aria-current={research ? "page" : undefined}>Research</a>
    </nav>}
    {access !== "allowed" ? <AdminNotice state={access} /> : research ? <Research base={API_ROOT} /> : <Overview />}
  </main>;
}

function Overview() {
  const [range, setRange] = useState("7d");
  const [revision, refresh] = useState(0);
  const [data, setData] = useState<Dashboard>();
  const [message, setMessage] = useState("Loading dashboard…");

  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    setData(undefined);
    setMessage("Loading dashboard…");
    apiFetch(`${API_BASE_URL}/monitoring/dashboard?range=${range}`, { signal })
      .then(async response => {
        if (response.status === 401) return setMessage("Sign in on the quiz homepage, then return here.");
        if (response.status === 403) return setMessage("This account does not have administrator access.");
        if (!response.ok) throw new Error();
        const report: Dashboard = await response.json();
        if (!signal.aborted) setData(report);
      }).catch(() => { if (!signal.aborted) setMessage("Dashboard unavailable. Try refreshing."); });
    const clear = () => { controller.abort(); setData(undefined); };
    const reload = () => refresh(v => v + 1);
    window.addEventListener("pagehide", clear);
    window.addEventListener("pageshow", reload);
    return () => {
      controller.abort();
      window.removeEventListener("pagehide", clear);
      window.removeEventListener("pageshow", reload);
    };
  }, [range, revision]);

  return <>
    <div className="ops-title"><h1>Site overview</h1>
      <div>{["24h", "7d", "30d"].map(r => <button key={r} aria-pressed={r === range}
        onClick={() => setRange(r)}>{r}</button>)}
        <button onClick={() => refresh(v => v + 1)}>↻ Refresh</button></div>
    </div>
    {data ? <Report data={data} hourly={range === "24h"} /> :
      <section role="status">{message} <a href="/">Back to quiz</a></section>}
  </>;
}

function Report({ data, hourly }: { data: Dashboard; hourly: boolean }) {
  const [metric, select] = useState("Page loads");
  const [audience, setAudience] = useState<Audience>("consumer");
  const totals: Counts = {};
  const rows = data.periods.map(({ label, counts: c, traffic }) => {
    Object.entries(c).forEach(([k,v]) => { totals[k] = (totals[k] || 0) + v; });
    return {
      label: hourly ? label.slice(11,16) : label.slice(5),
      full: label,
      "Page loads": c.views || 0, "Completions": completed(c),
      ...chartMetrics(traffic, audience)
    };
  });
  const t = (key: string) => totals[key] || 0;
  const cards = [
    ["Page loads", number(t("views")), number(t("UNKNOWN")) + " without storage"],
    ["Quiz completions", number(completed(totals)), number(t("DAILY_RANKED") + t("DAILY_PRACTICE")) + " daily challenges"],
    ...(["consumer", "research"] as const).map(key => {
      const group = data.traffic?.[key];
      return [key === "consumer" ? "Consumer requests" : "Research requests",
        group ? number(group.requests) : "—",
        group?.p95 != null ? `P95 · ${number(group.p95)} ms` : "No timing data"];
    })
  ];
  return <>
    <p>{data.zone} · Includes the current partial {hourly ? "hour" : "day"}. Traffic can lag by 30 seconds.</p>
    <div className="ops-cards">{cards.map(([title,value,note]) =>
      <section key={title}><small>{title}</small><strong>{value}</strong><p>{note}</p></section>)}</div>
    <ApiPerformance traffic={data.traffic} />
    <section>
      <div className="ops-title"><h2>Activity</h2>
        <div className="ops-chart-controls">
          {metric !== "Page loads" && metric !== "Completions" &&
            <select aria-label="API traffic" value={audience} onChange={e => setAudience(e.target.value as Audience)}>
              <option value="consumer">Consumer</option><option value="research">Research</option>
            </select>}
          <select aria-label="Chart metric" value={metric} onChange={e => select(e.target.value)}>
            {Object.keys(rows[0]).slice(2).map(k => <option key={k}>{k}</option>)}
          </select>
        </div>
      </div>
      <ResponsiveContainer width="100%" height={245}>
        <AreaChart data={rows} margin={{ top: 12, right: 12, bottom: 0, left: -10 }}>
          <defs><linearGradient id="activity" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#ff7b6b" stopOpacity={0.4}/>
            <stop offset="100%" stopColor="#ff7b6b" stopOpacity={0}/>
          </linearGradient></defs>
          <CartesianGrid vertical={false} stroke="#2b3545"/>
          <XAxis dataKey="label" minTickGap={24} stroke="#a5b1c3" fontSize={12}/>
          <YAxis allowDecimals={false} stroke="#a5b1c3" fontSize={12}/>
          <Tooltip contentStyle={{background:"#101720", borderColor:"#39485d"}} labelFormatter={(_,items) => items[0]?.payload.full}/>
          <Area dataKey={metric} type="linear" stroke="#ff7b6b" strokeWidth={2.5} fill="url(#activity)" isAnimationActive={false}/>
        </AreaChart>
      </ResponsiveContainer>
      <p>Missing counts appear as zero. Response times are blank when no requests were recorded.</p>
    </section>
    <div className="ops-grid">
      <Breakdown title="Quiz completions" labels={titles} values={modes.map(t)}/>
      <Breakdown title="Browser visits" labels={["First visit", "Returning", "Same-day reloads"]}
        values={["NEW","RETURNING","REPEAT"].map(t)}
        note="Estimated from browser storage. A returning browser counts once per day."/>
      <Breakdown title="By league" labels={["NBA","NFL","MLB","NHL","EPL","Mixed"]}
        values={["NBA","NFL","MLB","NHL","EPL","MIXED"].map(k => t("league_" + k))}/>
      <Breakdown title="By difficulty" labels={["Easy","Medium","Hard"]}
        values={["EASY","MEDIUM","HARD"].map(k => t("difficulty_" + k))}
        note={`Mean score · ${average(t("points"), t("scored"))} points. League, difficulty and scores cover newly recorded standard quizzes.`}/>
    </div>
    <Uptime />
  </>;
}

function Breakdown({title, labels, values, note}: {title: string; labels: string[]; values: number[]; note?: string}) {
  const total = values.reduce((a,b) => a+b, 0);
  return <section><h2>{title}</h2>
    {labels.map((label,i) => <div className="ops-bar" key={label}>
      <span>{label}</span><meter min={0} max={total || 1} value={values[i]}/><b>{number(values[i])}</b>
    </div>)}
    {note && <p>{note}</p>}
  </section>;
}

type Run = { conclusion: string; created_at: string; id: number };
function Uptime() {
  const [runs, setRuns] = useState<Run[]>();
  useEffect(() => {
    const controller = new AbortController();
    fetch("https://api.github.com/repos/basdeo27/SportsQuiz/actions/workflows/uptime.yml/runs?status=completed&per_page=60",
      { credentials: "omit", referrerPolicy: "no-referrer", signal: controller.signal })
      .then(res => res.ok ? res.json() : Promise.reject())
      .then(body => setRuns(body.workflow_runs ?? [])).catch(() => setRuns([]));
    return () => controller.abort();
  }, []);
  const latest = runs?.[0];
  return <section><div className="ops-title"><h2>Production checks</h2>
    <a href="https://github.com/basdeo27/SportsQuiz/actions/workflows/uptime.yml">GitHub Actions ↗</a></div>
    {latest && runs ? <>
      <p>{runs.filter(r => r.conclusion === "success").length} of the last {runs.length} checks passed · Latest {latest.conclusion} at {new Date(latest.created_at).toLocaleString()}</p>
      <div className="ops-history">{[...runs].reverse().map(r => <a key={r.id} data-result={r.conclusion}
        title={new Date(r.created_at).toLocaleString() + " · " + r.conclusion}
        aria-label={r.created_at + " " + r.conclusion} href={`https://github.com/basdeo27/SportsQuiz/actions/runs/${r.id}`}/>)}</div>
      {Date.now() - Date.parse(latest.created_at) > 1_200_000 && <p>Check history is stale. Verify the schedule in GitHub.</p>}
    </> : <p>{runs ? "Check history unavailable." : "Loading checks…"}</p>}
  </section>;
}
