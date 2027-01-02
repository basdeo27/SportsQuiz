import assert from 'node:assert/strict';
import { test, after } from 'node:test';
import { createServer } from 'vite';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const vite = await createServer({ server: { middlewareMode: true, ws: false, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true } });
after(() => vite.close());
const research = await vite.ssrLoadModule('/src/Research.tsx');
const { CostReport, researchTotals, dailyCsv } = await vite.ssrLoadModule('/src/features/research/CostReport.tsx');
const { BatchForm, RunList } = research;
const settings = { subjectCount: 10, candidatesPerSubject: 8, enabled: true, time: "06:00", zone: "America/Toronto" };
const form = (schedule, hints = true) => renderToStaticMarkup(createElement(BatchForm, { settings, hints, schedule }));

test("one-off forms show the batch size without schedule controls", () => {
  assert.match(form(true), /Save schedule/);
  assert.match(form(true), /America\/Toronto/);
  assert.match(form(false), /310 hints in this batch/);
  assert.doesNotMatch(form(false), /Run automatically|Save schedule|America\/Toronto/);
  assert.match(form(false, false), /80 candidates in this batch/);
});

const row = (status, attempts = 1) => renderToStaticMarkup(createElement(RunList, { runs: [{
  id: "daily-2026-12-26", format: { topic: "nhl", contentType: "athlete_hint" }, createdAt: 0,
  candidatesGenerated: 9, candidatesExpected: 80, subjectsCompleted: 1, subjectsRequested: 10,
  status, attempts
}] }));

test("run history displays checkpoint progress and only valid actions", () => {
  assert.match(row("RUNNING"), /9 \/ 80 candidates/);
  assert.match(row("RUNNING"), /1 \/ 10 athletes complete/);
  for (const state of ["QUEUED", "RUNNING"]) assert.match(row(state), />Cancel</);
  for (const state of ["CANCELLED", "FAILED"]) {
    assert.match(row(state), />Retry</);
    assert.doesNotMatch(row(state, 3), />Retry</);
  }
  for (const state of ["QUEUED", "RUNNING", "CANCELLED", "FAILED"])
    assert.match(row(state, 3), />Stop and review</);
  for (const state of ["STOPPED", "COMPLETED"]) {
    assert.doesNotMatch(row(state), /button/);
    assert.match(row(state), /Review hints/);
  }
});

test("completed and partial batches link to their saved hints", () => {
  assert.match(row("COMPLETED"), /href="\/admin\?tab=research&amp;review=daily-2026-12-26">Review hints/);
  assert.match(row("FAILED"), /Review hints/);
  const empty = renderToStaticMarkup(createElement(RunList, { runs: [{
    id: "manual-new", format: { topic: "nhl", contentType: "athlete_hint" }, createdAt: 0,
    candidatesGenerated: 0, candidatesExpected: 8, subjectsCompleted: 0, subjectsRequested: 1,
    status: "QUEUED", attempts: 0
  }] }));
  assert.doesNotMatch(empty, /Review hints|Stop and review/);
});

test("hints render before votes load and only link to HTTPS sources", () => {
  const render = source => renderToStaticMarkup(createElement(research.HintReview,
    { hint: { index: 0, athleteId: "1", text: "Saved moment", source }, url: "/review" }));
  assert.match(render("https://example.org/game"), /Saved moment.*View source/);
  assert.doesNotMatch(render("javascript:alert(1)"), /View source/);
});

test("review distinguishes an admin's vote from overall approval", () => {
  const render = review => renderToStaticMarkup(createElement(research.VoteControls,
    { review: { minimumResponses: 1, ...review }, saving: false }));
  assert.match(render({ up: 0, down: 0, myVote: null }), /Pending.*Awaiting your vote/);
  assert.match(render({ up: 3, down: 2, approved: true, myVote: "DOWN" }),
    /aria-pressed="true">👎 Reject.*Approved.*3\/5 in favour \(60%\)/);
});

test("personal pending filter keeps drafts and excludes submitted batches", () => {
  const runs = ["PENDING", "IN_PROGRESS", "REVIEWED"].map(reviewStatus => ({
    id: "manual-" + reviewStatus, reviewStatus, format: { topic: "nhl", contentType: "athlete_hint" },
    createdAt: 0, candidatesGenerated: 5, candidatesExpected: 5, subjectsCompleted: 1, subjectsRequested: 1,
    status: "COMPLETED", attempts: 1
  }));
  const render = pendingOnly => renderToStaticMarkup(createElement(RunList, { runs, pendingOnly }));
  assert.match(render(true), /Pending review.*In progress/);
  assert.doesNotMatch(render(true), /View review|Reviewed/);
  assert.match(render(false), /Reviewed.*View review/);
});

test("submitted votes lock both actions while drafts remain editable", () => {
  const render = submitted => renderToStaticMarkup(createElement(research.VoteControls, {
    review: { up: 0, down: 0, minimumResponses: 1, myVote: "UP" }, submitted, saving: false
  }));
  assert.equal(render(true).match(/disabled/g).length, 2);
  assert.doesNotMatch(render(false), /disabled/);
  assert.match(render(false), /Draft saved/);
});

test("failure emails can target a scheduled run with no saved hints", () => {
  assert.match(row("FAILED"), /id="daily-2026-12-26"/);
});

test("research dossiers separate attributed notes, missing categories and legacy hints", () => {
  const hint = { index: 0, athleteId: "a", category: "quote_by", text: "“Keep moving.”",
    note: "Interview, 2021", source: "https://example.org/interview" };
  const html = renderToStaticMarkup(createElement(research.HintReview, { hint }));
  assert.match(html, /athlete’s own quotes.*Keep moving.*Editor note.*Interview, 2021.*View source/);
  const md = research.researchMarkdown({
    subjects: [{ id: "a", name: "Example" }, { id: "b", name: "Second" }],
    candidates: [hint, { index: 1, athleteId: "b", text: "Previous option" }]
  });
  assert.equal(md.match(/^### 10\. Tangential social media/gm).length, 2);
  assert.match(md, /\n## 01\. Example/);
  assert.match(md, /\*\*Editor note:\*\* Interview, 2021/);
  assert.match(md, /\[Source\]\(<https:\/\/example.org\/interview>\)/);
  assert.match(md, /No sourced option saved/);
  assert.match(md, /Earlier hints[\s\S]*Previous option/);
});

test("dossier presets and approved library distinguish alternatives from category gaps", () => {
  const { quick, standard, Builder } = research;
  assert.equal(Object.keys(quick).length, 11);
  assert.equal(Object.values(standard).reduce((a,b) => a+b), 31);
  assert.match(form(false), /Standard · 31.*Quick · 11.*Stories and unusual facts/);
  const options = Array.from({ length: 6 }, (_, index) => ({
    runId: "r", key: "nba:1", name: "Player", hint: { index, category: "quote_by", text: "Text " + index }
  }));
  const html = renderToStaticMarkup(createElement(Builder, { options }));
  assert.match(html, /26 gaps against Standard/);
  assert.match(html, /Research missing options/);
  assert.match(html, /disabled="">Download editorial draft/);
});

test("cost per approval includes wasted spend and excludes unresolved holds", () => {
  const rows = [
    { day: "2026-12-27", costMicros: 500000, requests: 2, unresolved: 1, generated: 0, reviewed: 0, approved: 0 },
    { day: "2026-12-26", costMicros: 1000000, requests: 3, unresolved: 0, generated: 6, reviewed: 4, approved: 3 }
  ];
  assert.equal(researchTotals(rows).approved, 3);
  const html = renderToStaticMarkup(createElement(CostReport, { rows }));
  assert.match(html, /2 awaiting review.*75.0% of 4 reviewed.*\$0.5000.*Incomplete spend/);
  assert.doesNotMatch(html, /Infinity|NaN/);
  assert.match(renderToStaticMarkup(createElement(CostReport, { rows: [] })), /No paid research/);
});

test("usage coverage excludes legacy requests and category rates weight submitted reviews", () => {
  const day = { day: "2026-12-26", costMicros: 50000, requests: 1, unresolved: 0,
    generated: 5, reviewed: 3, approved: 2 };
  const usage = { inputTokens: 875, outputTokens: 99, cacheWrites: 50, hourWrites: 10,
    cacheReads: 500, searches: 1, requests: 1 };
  const rows = [
    { ...day, usage: { sonnet: usage }, categories: {
      moment: { generated: 4, reviewed: 3, approved: 2 },
      story: { generated: 1, reviewed: 0, approved: 0 } } },
    { ...day, day: "2026-12-25", usage: { sonnet: usage }, generated: 1, reviewed: 1, approved: 1,
      categories: { moment: { generated: 1, reviewed: 1, approved: 1 } } },
    { ...day, day: "2026-12-24", categories: { uncategorized: day } }
  ];
  const totals = researchTotals(rows);
  assert.equal(totals.usage.sonnet.inputTokens, 1750);
  assert.equal(totals.usage.sonnet.searches, 2);
  assert.deepEqual(totals.categories.moment, { generated: 5, reviewed: 4, approved: 3 });
  const html = renderToStaticMarkup(createElement(CostReport, { rows }));
  assert.match(html, /2 of 3 requests/);
  assert.match(html, /Famous moments[^]*?75.0%/);
  assert.match(html, /Stories and unusual facts[^]*?—/);
  assert.match(html, /Uncategorized/);
  const csv = dailyCsv(rows).split("\r\n");
  assert.match(csv[1], /,1,875,99,50,500,1$/);
  assert.match(csv[3], /,0,,,,,$/);
});
