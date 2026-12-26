import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import ts from "typescript";

const source = readFileSync(new URL("../src/traffic.ts", import.meta.url), "utf8")
  .replace("import.meta.env.VITE_API_BASE_URL", "undefined");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS }
}).outputText;

test("visit tracking sends only categories and works without storage", async () => {
  let date;
  const storage = {
    getItem() { return date; },
    setItem(_, value) { date = value; }
  };
  const calls = [];
  const apiFetch = (url, init) => calls.push([url, init]);
  const exports = {};
  new Function("require", "exports", "localStorage", compiled)(() => ({ apiFetch }), exports, storage);
  await exports.recordVisit();
  await exports.recordVisit();
  date = "2000-01-01";
  await exports.recordVisit();
  storage.getItem = () => { throw new Error("blocked"); };
  await exports.recordVisit();
  assert.deepEqual(calls, ["NEW", "REPEAT", "RETURNING", "UNKNOWN"].map(kind =>
    ["/v0/monitoring/visit?kind=" + kind, { method: "POST", keepalive: true }]));
});
