import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';

const vite = await createServer({
  server: { middlewareMode: true, ws: false, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true },
});
after(() => vite.close());
const { default: App } = await vite.ssrLoadModule('/src/App.tsx');
const { useAppState } = await vite.ssrLoadModule('/src/useAppState.ts');
const { useDaily } = await vite.ssrLoadModule('/src/features/daily/useDaily.ts');
const { useAccount } = await vite.ssrLoadModule('/src/features/account/useAccount.ts');

test('home renders both game choices and hides private screens', () => {
  const html = renderToStaticMarkup(createElement(App));
  assert.match(html, /Athlete of the day/);
  assert.match(html, /Build a quiz/);
  assert.doesNotMatch(html, /My Account|href="\/admin"|Practice/);
});

function session(t, respond) {
  const storage = new Map();
  const screens = [];
  const calls = [];
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    const path = new URL(url, 'http://localhost').pathname;
    calls.push([options?.method ?? 'GET', path]);
    return respond(path);
  });
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage');
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: {
    getItem: key => storage.get(key),
    setItem: (key, value) => storage.set(key, value),
    removeItem: key => storage.delete(key),
  } });
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'sessionStorage', previous);
    else delete globalThis.sessionStorage;
  });

  let daily, account;
  function Session() {
    const app = { ...useAppState(), authRestoring: false, returnToDaily: true,
      setScreen: screen => screens.push(screen) };
    daily = useDaily(app, () => app.setScreen('login'));
    account = useAccount(app, daily);
    return null;
  }
  renderToStaticMarkup(createElement(Session));
  return { daily, account, storage, screens, calls };
}

test('sign-in requested by the daily challenge returns the player to ranked play', async t => {
  let signedIn = false;
  const { daily, account, screens, storage, calls } = session(t, path => {
    if (path.endsWith('/account/login')) {
      signedIn = true;
      return Response.json({ id: 'player', emailVerified: true });
    }
    return signedIn ? Response.json({ ranked: true, sessionId: 'attempt', hints: [] })
      : Response.json({}, { status: 401 });
  });
  await daily.startDaily();
  await account.login();
  assert.deepEqual(screens, ['login', 'daily']);
  assert.deepEqual(calls.map(([method, path]) => [method, path.slice(path.lastIndexOf('/v0'))]),
    [['POST', '/v0/daily'], ['POST', '/v0/account/login'], ['POST', '/v0/daily']]);
  assert.equal(storage.get('sportsQuizRankedAttempt'), 'attempt');
});

test('restoring a completed attempt clears the saved ID without starting a new game', async t => {
  const { daily, storage, calls, screens } = session(t, () =>
    Response.json({ ranked: true, completed: true, hints: [], finalScore: 42 }));
  storage.set('sportsQuizRankedAttempt', 'ranked#1');
  await daily.resumeRankedAttempt(() => false);
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], 'GET');
  assert.match(calls[0][1], /\/daily\/sessions\/ranked%231$/);
  assert.deepEqual(screens, ['daily-done']);
  assert.equal(storage.size, 0);
});

test('logo setup passes the selected league to gameplay', async t => {
  const { useQuiz } = await vite.ssrLoadModule('/src/features/quiz/useQuiz.ts');
  let quiz, request, screen;
  function Setup() {
    quiz = useQuiz({ ...useAppState(), setScreen: value => { screen = value; } });
    if (!quiz.setup.selectedLeagues.size) quiz.setup.toggleLeague('MLB');
    return null;
  }
  renderToStaticMarkup(createElement(Setup));
  t.mock.method(globalThis, 'fetch', async (_url, options) => {
    request = JSON.parse(options.body);
    return Response.json({ quizId: 'custom', year: null, questions: [] });
  });
  await quiz.startQuiz();
  assert.equal(request.type, 'LOGO');
  assert.deepEqual(request.leagues, ['MLB']);
  assert.equal(screen, 'quiz');
});
