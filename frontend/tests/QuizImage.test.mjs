import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import ts from 'typescript';

const file = new URL('../src/QuizImage.tsx', import.meta.url);
const require = createRequire(file);
const compiled = ts.transpileModule(readFileSync(file, 'utf8'), {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, esModuleInterop: true }
}).outputText;
const loaded = {};
new Function('require', 'exports', compiled)(require, loaded);
const { QuizImage } = loaded;

test('NHL portrait preferences use distinct ESPN IDs and fall back once', () => {
  const roster = require('../../src/main/resources/data/faces/2026/nhl.json');
  const used = new Set(roster.filter(p => !p.id.startsWith('ep-')).map(p => p.id));
  const entries = Object.entries(require('./nhlPortraits.json'));
  assert.ok(entries.length);
  for (const [src, id] of entries) {
    assert.ok(roster.some(p => p.headshotUrl === src && p.id.startsWith('ep-')));
    assert.match(id, /^\d+$/);
    assert.ok(!used.has(id), id);
    used.add(id);
    const { props } = QuizImage({ src, alt: 'NHL' });
    assert.equal(props.src, `https://a.espncdn.com/i/headshots/nhl/players/full/${id}.png`);
    let writes = 0;
    const currentTarget = { get src() { return writes ? src : props.src; }, set src(url) { assert.equal(url, src); writes++; } };
    props.onError({ currentTarget });
    props.onError({ currentTarget });
    assert.equal(writes, 1);
  }
});

test('unmapped images use the original URL directly', () => {
  const { props } = QuizImage({ src: '/logo.png', alt: 'Logo' });
  assert.equal(props.src, '/logo.png');
  assert.equal(props.onError, undefined);
});
