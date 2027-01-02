type Timing = {
  requests: number;
  duration: number;
  clientErrors: number;
  serverErrors: number;
  p50: number | null;
  p95: number | null;
  p99: number | null;
};

export type Traffic = { consumer: Timing; research: Timing; unclassified: number };
export type Audience = "consumer" | "research";

const format = (n: number) => n.toLocaleString("en-US", { maximumFractionDigits: 1 });
const ms = (n: number | null) => n === null ? "—" : format(n) + " ms";

export function chartMetrics(traffic: Traffic | undefined, audience: Audience) {
  const legacyOnly = traffic && traffic.unclassified > 0 &&
    !traffic.consumer.requests && !traffic.research.requests;
  const group = legacyOnly ? undefined : traffic?.[audience];
  return {
    "API requests": group?.requests ?? null,
    "Server errors": group?.serverErrors ?? null,
    "Mean (ms)": group?.requests ? Math.round(group.duration / group.requests) : null,
    "P50 (ms)": group?.p50 ?? null,
    "P95 (ms)": group?.p95 ?? null,
    "P99 (ms)": group?.p99 ?? null,
  };
}

function TimingRow({ label, timing }: { label: string; timing: Timing }) {
  const { requests, duration, p50, p95, p99, clientErrors, serverErrors } = timing;
  return <tr>
    <th scope="row">{label}</th>
    <td>{format(requests)}</td>
    <td>{ms(requests ? duration / requests : null)}</td>
    <td>{ms(p50)}</td><td>{ms(p95)}</td><td>{ms(p99)}</td>
    <td>{format(clientErrors)}</td>
    <td>{format(serverErrors)} {requests > 0 && `(${format(serverErrors * 100 / requests)}%)`}</td>
  </tr>;
}

export function ApiPerformance({ traffic }: { traffic?: Traffic }) {
  if (!traffic) return <section><h2>API performance</h2><p>Traffic breakdown unavailable.</p></section>;
  return <section>
    <h2>API performance</h2>
    <div className="ops-timings" tabIndex={0} role="region" aria-label="Response times and errors">
      <table aria-label="API performance by traffic type">
        <thead><tr>{["Traffic", "Requests", "Mean", "P50", "P95", "P99", "4xx", "5xx"].map(label =>
          <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>
          <TimingRow label="Consumer" timing={traffic.consumer} />
          <TimingRow label="Research" timing={traffic.research} />
        </tbody>
      </table>
    </div>
    <p>Percentiles estimate server response time using rounded-up intervals. P95 means 95% of requests
      finished within the displayed time. Research covers the admin research API.</p>
    {traffic.unclassified > 0 && <p>{format(traffic.unclassified)} older requests have no traffic type or
      percentile data and are excluded from both groups.</p>}
  </section>;
}
