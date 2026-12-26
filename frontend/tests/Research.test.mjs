import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ts from 'typescript';

const require = createRequire(import.meta.url);
const source = readFileSync(new URL('../src/Research.tsx', import.meta.url), 'utf8');
const compiled = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS }
}).outputText;
const componentModule = { exports: {} };
new Function('require', 'module', 'exports', compiled)(id => id === './api' ? {} : require(id), componentModule, componentModule.exports);
const { BatchForm, RunList } = componentModule.exports;
const settings = { subjectCount: 10, candidatesPerSubject: 8, enabled: true, time: "06:00", zone: "America/Toronto" };
const form = (schedule, hints = true) => renderToStaticMarkup(createElement(BatchForm, { settings, hints, schedule }));

test("one-off forms show the batch size without schedule controls", () => {
  assert.match(form(true), /Save schedule/);
  assert.match(form(true), /America\/Toronto/);
  assert.match(form(false), /80 hints in this batch/);
  assert.doesNotMatch(form(false), /checkbox|Save schedule|America\/Toronto/);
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
    assert.doesNotMatch(row(state, 3), /button/);
  }
  assert.doesNotMatch(row("COMPLETED"), /button/);
});

test("completed and partial batches link to their saved hints", () => {
  assert.match(row("COMPLETED"), /href="\/admin\?tab=research&amp;review=daily-2026-12-26">Review hints/);
  assert.match(row("FAILED"), /Review hints/);
  const empty = renderToStaticMarkup(createElement(RunList, { runs: [{
    id: "manual-new", format: { topic: "nhl", contentType: "athlete_hint" }, createdAt: 0,
    candidatesGenerated: 0, candidatesExpected: 8, subjectsCompleted: 0, subjectsRequested: 1,
    status: "QUEUED", attempts: 0
  }] }));
  assert.doesNotMatch(empty, /Review hints/);
});

test("hints render before votes load and only link to HTTPS sources", () => {
  const render = source => renderToStaticMarkup(createElement(componentModule.exports.HintReview,
    { hint: { index: 0, athleteId: "1", text: "Saved moment", source }, url: "/review" }));
  assert.match(render("https://example.org/game"), /Saved moment.*View source/);
  assert.doesNotMatch(render("javascript:alert(1)"), /View source/);
});

test("review distinguishes an admin's vote from overall approval", () => {
  const render = review => renderToStaticMarkup(createElement(componentModule.exports.VoteControls,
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
  const render = submitted => renderToStaticMarkup(createElement(componentModule.exports.VoteControls, {
    review: { up: 0, down: 0, minimumResponses: 1, myVote: "UP" }, submitted, saving: false
  }));
  assert.equal(render(true).match(/disabled/g).length, 2);
  assert.doesNotMatch(render(false), /disabled/);
  assert.match(render(false), /Draft saved/);
});
