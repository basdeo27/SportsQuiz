import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ts from 'typescript';

const require = createRequire(import.meta.url);
const source = readFileSync(new URL('../src/AdminAccess.tsx', import.meta.url), 'utf8');
const compiled = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS }
}).outputText;
const componentModule = { exports: {} };
new Function('require', 'module', 'exports', compiled)(require, componentModule, componentModule.exports);
const { accessState, AdminNotice } = componentModule.exports;
const notice = state => renderToStaticMarkup(createElement(AdminNotice, { state }));

test("both tabs distinguish signed-out visitors from signed-in players", () => {
  for (const research of [true, false]) {
    const guest = notice(accessState(401, research));
    assert.match(guest, /Sign in required/);
    const player = notice(accessState(403, research));
    assert.match(player, /Admin access required/);
    assert.match(player, /href="\/"/);
    assert.doesNotMatch(guest + player, /unexpected error|QUIZ_RESEARCH_ENABLED/i);
  }
});

test("only authorized visitors see disabled research, with a retry for connection failures", () => {
  assert.equal(accessState(200, true, false), "disabled");
  assert.equal(accessState(200, false, false), "allowed");
  assert.equal(accessState(200, true, true), "allowed");
  assert.equal(accessState(200, false), "unavailable");
  assert.match(notice(accessState(500, true)), /Try again/);
});

test("the main navigation requires verified admin access regardless of research availability", () => {
  for (const enabled of [true, false]) {
    assert.equal(accessState(200, false, enabled), "allowed");
    for (const status of [401, 403, 500]) {
      assert.notEqual(accessState(status, false, enabled), "allowed");
    }
  }
  assert.notEqual(accessState(200, false, undefined), "allowed");
});
