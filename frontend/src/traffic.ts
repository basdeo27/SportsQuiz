import { apiFetch } from "./api";

export async function recordVisit() {
  let kind = "UNKNOWN";
  try {
    const key = "sportsQuizLastVisit";
    const today = new Date().toLocaleDateString("en-CA", { timeZone: "Europe/London" });
    const previous = localStorage.getItem(key);
    localStorage.setItem(key, today);
    kind = !previous ? "NEW" : previous === today ? "REPEAT" : "RETURNING";
  } catch { /* Storage may be unavailable in private browsing. */ }
  const base = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
  await apiFetch(`${base}/v0/monitoring/visit?kind=${kind}`, { method: "POST", keepalive: true });
}
