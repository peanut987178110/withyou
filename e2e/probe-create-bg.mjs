/* Device-side check for the create-screen background bug.
 *
 * The complaint was "创建账号的时候背景色换了不生效" — picking a background on the
 * create screen repainted nothing. The cause was CSS: the gradient was
 * hard-coded on `.portrait-stage` while the picker only set variables on the
 * transparent portrait inside it. This script measures the stage's *computed*
 * background on the real WebView, taps the real swatch, and measures again.
 */
import { connect, listTargets } from './cdp.mjs';

const CDP_HTTP = process.env.WY_CDP || 'http://127.0.0.1:9333';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const targets = await listTargets(CDP_HTTP);
const target = targets.find((t) => t.type === 'page');
if (!target) throw new Error('no page target');
const c = await connect(target.webSocketDebuggerUrl);

const results = [];
const check = (ok, label, extra) => {
  results.push({ ok, label });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${label}${extra ? '  ' + JSON.stringify(extra) : ''}`);
};

/** Tap an element the way a finger does, at its centre. */
async function tap(selector) {
  const box = await c.evaluate(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return null;
    el.scrollIntoView({ block: 'center' });
    const r = el.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
  })()`);
  if (!box) throw new Error(`no such element: ${selector}`);
  await sleep(200);
  const fresh = await c.evaluate(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    const r = el.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
  })()`);
  await c.send('Input.dispatchTouchEvent', {
    type: 'touchStart', touchPoints: [{ x: fresh.x, y: fresh.y }],
  });
  await c.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await sleep(320);
}

const stageBg = () => c.evaluate(
  `getComputedStyle(document.querySelector('#portrait-stage')).backgroundImage`);

// A fresh account, so the create route is reachable without disturbing the
// signed-in demo account the other suites use.
const boot = await c.evaluate(`(async () => {
  const base = (document.querySelector('meta[name=wy-api]') || {}).content || '/api/v1';
  const tag = Math.random().toString(36).slice(2, 10);
  const reg = await fetch(base + '/auth/register', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: 'bg' + tag + '@wy.demo', password: 'secret123',
                           display_name: 'bg', locale: 'zh' }),
  }).then((r) => r.json());
  await fetch(base + '/auth/attestation', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + reg.data.token },
    body: JSON.stringify({ age_verified: true, region: 'CN', locale: 'zh' }),
  });
  localStorage.setItem('wy_token', reg.data.token);
  location.hash = '#/create';
  return !!reg.data.token;
})()`);
check(boot === true, 'fresh account created for the create-screen check');
await sleep(1600);

const onCreate = await c.evaluate(`location.hash`);
check(onCreate === '#/create', 'landed on the create screen', { hash: onCreate });

const before = await stageBg();
check(!!before && /gradient/.test(before), 'stage paints a gradient before any tap',
  { bg: String(before).slice(0, 44) });

const swatches = await c.evaluate(`document.querySelectorAll('#create-look [data-pick="bg"]').length`);
check(swatches >= 4, 'the background row offers several swatches', { swatches });

await tap('#create-look [data-pick="bg"][data-value="mint"]');
const after = await stageBg();
check(after !== before, 'tapping a background repaints the stage', {
  before: String(before).slice(0, 44), after: String(after).slice(0, 44),
});

const selected = await c.evaluate(`(() => {
  const el = document.querySelector('#create-look [data-pick="bg"][data-value="mint"]');
  return !!el && el.classList.contains('on');
})()`);
check(selected, 'the tapped swatch is marked selected');

// And the choice has to survive into the created companion.
const hair = await c.evaluate(`(() => {
  const el = document.querySelector('#portrait-stage .portrait');
  return el ? el.getAttribute('style') : '';
})()`);
check(/--bg-a/.test(hair || ''), 'the portrait carries the background variables', {
  style: String(hair).slice(0, 50),
});

const shot = await c.send('Page.captureScreenshot', { format: 'png', fromSurface: true });
const fs = await import('node:fs');
fs.writeFileSync('screenshots/device-04d-create-bg.png', Buffer.from(shot.data, 'base64'));
console.log('screenshot: screenshots/device-04d-create-bg.png');

const failed = results.filter((r) => !r.ok).length;
console.log(`\n${results.length - failed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
