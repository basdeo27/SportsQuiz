import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ts from 'typescript';

const require = createRequire(import.meta.url);
const source = readFileSync(new URL('../src/features/monitoring/ApiPerformance.tsx', import.meta.url), 'utf8');
const compiled = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS }
}).outputText;
const componentModule = { exports: {} };
new Function('require', 'module', 'exports', compiled)(require, componentModule, componentModule.exports);

const { ApiPerformance, chartMetrics } = componentModule.exports;
const consumer = { requests: 2, duration: 10, p50: 0, p95: 10, p99: 10, clientErrors: 1, serverErrors: 0 };
const research = { requests: 1, duration: 40, p50: 40, p95: 40, p99: 40, clientErrors: 0, serverErrors: 1 };
const empty = { requests: 0, duration: 0, p50: null, p95: null, p99: null, clientErrors: 0, serverErrors: 0 };

test('consumer and research totals, errors and latency stay separate', () => {
  const traffic = { consumer, research, unclassified: 12 };
  const html = renderToStaticMarkup(createElement(ApiPerformance, { traffic }));
  assert.match(html, /Consumer<\/th><td>2<\/td><td>5 ms<\/td><td>0 ms/);
  assert.match(html, /Research<\/th><td>1<\/td><td>40 ms/);
  assert.match(html, /12 older requests/);
  const player = chartMetrics(traffic, 'consumer');
  assert.equal(player['API requests'], 2);
  assert.equal(player['Server errors'], 0);
  assert.equal(player['P50 (ms)'], 0);
  assert.equal(player['P95 (ms)'], 10);
  const admin = chartMetrics(traffic, 'research');
  assert.equal(admin['Server errors'], 1);
  assert.equal(admin['P99 (ms)'], 40);
});

test('missing timing data is distinct from a zero millisecond sample', () => {
  const traffic = { consumer: empty, research: empty, unclassified: 0 };
  const html = renderToStaticMarkup(createElement(ApiPerformance, { traffic }));
  assert.doesNotMatch(html, /NaN|Infinity|0 ms/);
  assert.equal(chartMetrics(traffic, 'research')['P95 (ms)'], null);
  assert.equal(chartMetrics(traffic, 'consumer')['API requests'], 0);
  assert.equal(chartMetrics({ ...traffic, unclassified: 20 }, 'consumer')['API requests'], null);
  assert.equal(chartMetrics(undefined, 'consumer')['Mean (ms)'], null);
});
