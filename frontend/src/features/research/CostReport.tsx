import { categories, usd } from "./labels";

type Counts = { generated: number; reviewed: number; approved: number };
type Usage = {
  requests: number; inputTokens: number; outputTokens: number; cacheWrites: number;
  hourWrites: number; cacheReads: number; searches: number;
};
export type Metrics = Counts & {
  day: string; costMicros: number; requests: number; unresolved: number;
  usage?: Record<string, Usage>;
  categories?: Record<string, Counts>;
};

export function researchTotals(rows: Metrics[]) {
  const total: Metrics = { day: "Total", costMicros: 0, requests: 0, unresolved: 0, generated: 0, reviewed: 0, approved: 0 };
  total.usage = {};
  total.categories = {};
  for (const row of rows) {
    for (const [model, usage] of Object.entries(row.usage ?? {})) {
      const sum = total.usage[model] ??= { requests: 0, inputTokens: 0, outputTokens: 0,
        cacheWrites: 0, hourWrites: 0, cacheReads: 0, searches: 0 };
      for (const key of Object.keys(sum) as (keyof Usage)[]) sum[key] += usage[key];
    }
    for (const [key, counts] of Object.entries(row.categories ?? {})) {
      const sum = total.categories[key] ??= { generated: 0, reviewed: 0, approved: 0 };
      sum.generated += counts.generated;
      sum.reviewed += counts.reviewed;
      sum.approved += counts.approved;
    }
    total.costMicros += row.costMicros;
    total.requests += row.requests;
    total.unresolved += row.unresolved;
    total.generated += row.generated;
    total.reviewed += row.reviewed;
    total.approved += row.approved;
  }
  return total;
}

const costPerApproval = (row: Metrics) => row.approved ? "$" + (row.costMicros / 1e6 / row.approved).toFixed(4) : "—";
const approvalRate = (row: Counts) => row.reviewed ? (100 * row.approved / row.reviewed).toFixed(1) + "%" : "—";

function usageColumns(row: Metrics) {
  const values = Object.values(row.usage ?? {});
  const sum = (key: keyof Usage) => values.reduce((n, usage) => n + usage[key], 0);
  return [sum("requests"), ...(["inputTokens", "outputTokens", "cacheWrites", "cacheReads", "searches"] as const)
    .map(key => values.length ? sum(key) : "")];
}

export function dailyCsv(rows: Metrics[]) {
  return ["Toronto day,Estimated USD,Requests,Unresolved,Generated,Reviewed,Approved,Approval rate,USD per approved hint,Tracked requests,Input tokens,Output tokens,Cache writes,Cache reads,Web searches",
    ...rows.map(r => [r.day, (r.costMicros / 1e6).toFixed(6), r.requests, r.unresolved, r.generated, r.reviewed,
      r.approved, r.reviewed ? r.approved / r.reviewed : "", r.approved ? r.costMicros / 1e6 / r.approved : "",
      ...usageColumns(r)].join(","))
  ].join("\r\n");
}

function download(csv: string, name: string) {
  const href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = href;
  link.download = name + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

export function CostReport({ rows }: { rows: Metrics[] }) {
  if (!rows.length) return <p>No paid research recorded in this period. Mock runs and activity before tracking began are excluded.</p>;
  const total = researchTotals(rows);
  const models = Object.entries(total.usage ?? {});
  const groups = Object.entries(total.categories ?? {}).sort(([, a], [, b]) => b.reviewed - a.reviewed);
  const tracked = models.reduce((n, [, u]) => n + u.requests, 0);
  return <>
    <div className="ops-cards">
      <div><small>Estimated spend</small><strong>{usd(total.costMicros)}</strong>{total.requests} requests</div>
      <div><small>Saved hints</small><strong>{total.generated}</strong>{total.generated - total.reviewed} awaiting review</div>
      <div><small>Approved</small><strong>{total.approved}</strong>{approvalRate(total)} of {total.reviewed} reviewed</div>
      <div><small>USD per approval</small><strong>{costPerApproval(total)}</strong>All reported costs</div>
    </div>
    {!!total.unresolved && <p role="status">Incomplete spend data · {total.unresolved} requests without usage reports. Their holds are excluded.</p>}
    <p>Toronto request dates with paid activity. Estimates use reported usage, including unsuccessful attempts.
      Current submitted reviews update earlier dates. A dash means there’s no denominator yet.</p>
    <div className="research-table" tabIndex={0}>
      <table aria-label="Daily research performance">
        <thead><tr>{["Day", "Spend (USD)", "Generated", "Reviewed", "Approved", "Approval rate", "USD / approval"].map(s => <th key={s}>{s}</th>)}</tr></thead>
        <tbody>{rows.map(r => <tr key={r.day}>
          <th scope="row">{r.day}</th><td>{usd(r.costMicros)}{r.unresolved ? " *" : ""}</td>
          <td>{r.generated}</td><td>{r.reviewed}</td><td>{r.approved}</td>
          <td>{approvalRate(r)}</td><td>{costPerApproval(r)}</td>
        </tr>)}</tbody>
      </table>
    </div>
    <button onClick={() => download(dailyCsv(rows), "research-costs-" + rows[0].day)}>Download daily CSV</button>

    <h3>Model usage</h3>
    <p>Token counts available for {tracked} of {total.requests} requests. Older reports and missing usage are excluded.
      Input excludes cache reads and writes.</p>
    {models.length > 0 && <div className="research-table" tabIndex={0}>
      <table aria-label="Model usage">
        <thead><tr>{["Model", "Requests", "Input tokens", "Output tokens", "Cache writes", "Cache reads", "Web searches"].map(s => <th key={s}>{s}</th>)}</tr></thead>
        <tbody>{models.map(([model, u]) => <tr key={model}><th scope="row">{model}</th>
          {[u.requests, u.inputTokens, u.outputTokens, u.cacheWrites, u.cacheReads, u.searches].map((v, i) =>
            <td key={i}>{v.toLocaleString("en-US")}</td>)}</tr>)}</tbody>
      </table>
    </div>}

    {groups.length > 0 && <>
      <h3>Hint categories</h3>
      <p>Approval rates use submitted reviews. Pending hints stay out of the denominator.</p>
      <div className="research-table" tabIndex={0}>
        <table aria-label="Hint category performance">
          <thead><tr>{["Category", "Generated", "Pending", "Reviewed", "Approved", "Approval rate"].map(s => <th key={s}>{s}</th>)}</tr></thead>
          <tbody>{groups.map(([key, c]) => <tr key={key}>
            <th scope="row">{categories[key as keyof typeof categories] ?? "Uncategorized"}</th>
            <td>{c.generated}</td><td>{c.generated - c.reviewed}</td><td>{c.reviewed}</td>
            <td>{c.approved}</td><td>{approvalRate(c)}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <button onClick={() => download(["Category,Generated,Reviewed,Approved,Approval rate",
        ...groups.map(([key, c]) => [key, c.generated, c.reviewed, c.approved, c.reviewed ? c.approved / c.reviewed : ""].join(","))
      ].join("\r\n"), "research-categories-" + rows[0].day)}>Download category CSV</button>
    </>}
  </>;
}
