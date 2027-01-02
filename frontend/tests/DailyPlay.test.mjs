import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ts from 'typescript';

const require = createRequire(import.meta.url);
const source = readFileSync(new URL('../src/DailyPlay.tsx', import.meta.url), 'utf8');
const compiled = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS }
}).outputText;
const componentModule = { exports: {} };
new Function('require', 'module', 'exports', compiled)(require, componentModule, componentModule.exports);

const render = (state, loading = false) => renderToStaticMarkup(
  createElement(componentModule.exports.DailyPlay, { state, loading, showSignInTip: true })
);

test('completed daily challenge stays visible and cannot be selected', () => {
  const html = render('completed');
  assert.match(html, /disabled="">Completed today/);
  assert.match(html, /Come back tomorrow/);
  assert.doesNotMatch(html, /Sign in|Play today/);
});

test('play is enabled only after checking availability', () => {
  assert.match(render('checking'), /disabled/);
  assert.match(render('available', true), /disabled/);
  assert.doesNotMatch(render('available'), /disabled/);
  assert.match(render('available'), /Sign in/);
  assert.match(render('unavailable'), /Try again/);
  assert.doesNotMatch(render('unavailable'), /Play today/);
});
