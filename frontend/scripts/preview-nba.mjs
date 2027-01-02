// Render the private benchmark with the same components and theme as daily play.
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { createElement as h } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createHash } from "node:crypto";
import { buildSync } from "esbuild";

const root = new URL("../", import.meta.url);
const league = process.argv.includes("--nhl") ? "nhl" : "nba";
const folder = new URL(`../.research/${league}/deterministic/`, root);
const read = url => readFileSync(url, "utf8");
const raw = read(new URL("drafts.json", folder));
const batch = JSON.parse(raw);
const comparison = process.argv.includes("--compare")
  ? JSON.parse(read(new URL("../refined/sonnet-vs-qwen.json", folder))) : null;
if (comparison && comparison.digest !== createHash("sha256").update(raw).digest("hex")) {
  throw new Error("Drafts changed. Run python3 -B -m scripts.research.nba.compare again.");
}
const models = Object.entries(comparison?.models ?? {});
const title = comparison ? "Qwen3 8B vs Claude Sonnet 4.6" : `${league.toUpperCase()} hint drafts`;
const theme = JSON.parse(read(new URL("../src/main/resources/branding/theme.json", root)));
const variables = Object.entries(theme.styles).map(([k, v]) => `--${k}:${v}`).join(";");
const css = read(new URL("src/styles.css", root));
const { outputFiles } = buildSync({
  entryPoints: [fileURLToPath(new URL("src/features/daily/DailyHintContent.tsx", root))],
  bundle: true, write: false, format: "esm", jsx: "automatic",
  define: { "process.env.NODE_ENV": '"production"' },
});
const { DailyHintContent } = await import("data:text/javascript;base64," +
  Buffer.from(outputFiles[0].contents).toString("base64"));
const players = batch.subjects.map((player, i) => {
  const hints = batch.candidates.filter(c => c.athleteId === player.id);
  const cards = hints.map(c => {
    if (!c.dailyHint) throw new Error(`Empty hint ${c.index}`);
    const sources = { ...batch.sharedSources, ...player.sources };
    const links = c.refs.map(ref => h("a", { href: sources[ref].url, key: ref }, ref));
    return h("section", { key: c.index, className: "card" },
      comparison && h("p", { className: "eyebrow" }, "Current card · " + c.category.replaceAll("_", " ")),
      h(DailyHintContent, { hint: c.dailyHint }),
      comparison && h("div", { className: "models" }, ...models.map(([name, model]) => {
        const row = model.cards[c.index];
        return h("article", { key: name }, h("h3", null, name),
          h("small", { className: row.status }, row.status === "review" ? "Passed structure" : "Rejected"),
          h("p", null, row.value));
      })),
      comparison && h("details", null, h("summary", null, "Original text supplied as facts"), c.text),
      h("details", null, h("summary", null, "Review notes and sources"),
        h("p", null, c.note), h("nav", null, ...links)));
  });
  return h("details", { key: player.id, open: i === 0, className: "player", name: "athlete" },
    h("summary", null, player.name), ...cards);
});
const page = renderToStaticMarkup(h("main", null,
  h("p", { className: "eyebrow" }, league === "nhl" ? "Private review · June 2024" : "Private review · Summer 2024"),
  h("h1", null, title),
  comparison && h("p", null, "Saved model edits use the original facts. The current cards include later additions. A structural pass still needs editorial review."),
  comparison && h("div", { className: "models" }, ...models.map(([name, m]) =>
    h("article", { key: name }, h("h3", null, name),
      h("p", null, m.passed + "/" + batch.candidates.length + " passed · $" + m.cost + " original API cost")))),
  ...players));
writeFileSync(new URL(comparison ? "../refined/sonnet-vs-qwen.html" : "preview.html", folder), `<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>${title}</title>
<style>:root{${variables}}${css}
main{max-width:960px;margin:auto;padding:32px 16px}
summary{cursor:pointer;padding:14px 0;color:var(--muted)}
.player>summary{font-size:1.35rem;font-weight:bold;color:var(--text);border-top:1px solid var(--line)}
.player[open]>summary,a{color:var(--accent)}
.player .card{margin:0 0 18px;width:100%;max-width:none;padding:20px}
main h1{margin-bottom:24px}nav{display:flex;gap:16px;flex-wrap:wrap;margin-top:12px}
.models{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,305px),1fr));gap:14px;margin:20px 0}
.models article{background:var(--surface-inset);padding:18px;border-radius:10px;border:1px solid var(--line)}
.models p,main>p{line-height:1.55;margin-top:8px}
.models small{color:var(--muted)}.models .rejected{color:var(--accent)}
.card>.eyebrow{margin-bottom:16px}
</style><body>${page}</body></html>`);
console.log(`Rendered ${batch.candidates.length} hints for ${players.length} players`);
