/**
 * Demo-mode E2E: the public door.
 *
 * `run.mjs` covers the product a signed-in user gets. This covers the other
 * half — a stranger with no account opening the link — and only makes sense
 * against a server started with WITHYOU_DEMO=1:
 *
 *   WITHYOU_DEMO=1 WITHYOU_DB=/tmp/wy-demo.db \
 *     python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8766
 *   node e2e/demo.mjs http://127.0.0.1:8766
 *
 * Exit code is non-zero if any assertion fails.
 */
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';

const BASE = process.argv[2] || 'http://127.0.0.1:8766';
const SHOTS = path.resolve('screenshots');
fs.mkdirSync(SHOTS, { recursive: true });

let failures = 0;
function log(ok, msg, extra) {
  if (!ok) failures += 1;
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}${extra ? '  ' + JSON.stringify(extra) : ''}`);
}

const settle = (page, ms = 400) => page.waitForTimeout(ms);

async function open() {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await context.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto(BASE + '/#/welcome', { waitUntil: 'domcontentloaded' });
  await settle(page, 900);
  return { browser, page, errors };
}

async function run() {
  // --- the server says the door exists -------------------------------------
  const meta = await (await fetch(BASE + '/api/v1/meta')).json();
  const block = meta && meta.data && meta.data.demo;
  log(!!block && block.enabled === true, 'meta advertises demo mode', block);

  const { browser, page, errors } = await open();

  // --- the landing page offers it ------------------------------------------
  const door = await page.$('[data-demo-guest]');
  log(!!door, 'the welcome page offers the guest door');
  const note = await page.textContent('#demo-note').catch(() => '');
  log(/12/.test(note || ''), 'the note says how long a guest session lasts', { note });

  // A guest button on the sign-in page is where a returning visitor looks.
  await page.evaluate(() => { location.hash = '#/signin'; });
  await settle(page, 600);
  log(!!(await page.$('[data-demo-guest]')) === false,
    'the sign-in page is unchanged — the door is on the landing page');

  await page.evaluate(() => { location.hash = '#/welcome'; });
  await settle(page, 600);

  // --- clicking it lands in a living app -----------------------------------
  await page.click('[data-demo-guest]');
  await page.waitForSelector('.home-hero', { timeout: 15000 }).catch(() => {});
  const hash = await page.evaluate(() => location.hash);
  log(hash === '#/home', 'the guest lands on Home, not in a setup wizard', { hash });

  const companion = await page.evaluate(() => {
    const n = document.querySelector('.home-hero .presence b');
    return n ? n.textContent.trim() : '';
  });
  log(!!companion, 'the guest already has a companion', { companion });
  await page.screenshot({ path: path.join(SHOTS, 'demo-guest-home.png') });

  // --- chat is already seeded and works ------------------------------------
  await page.evaluate(() => { location.hash = '#/chat'; });
  await page.waitForSelector('#composer', { timeout: 10000 }).catch(() => {});
  await settle(page, 600);
  const seeded = await page.evaluate(
    () => document.querySelectorAll('.msg, .bubble, .message').length);
  log(seeded >= 2, 'the guest conversation is not empty', { seeded });

  await page.fill('#composer textarea, #composer input', 'Hello there');
  await page.keyboard.press('Enter').catch(() => {});
  await settle(page, 1500);
  const after = await page.evaluate(
    () => document.querySelectorAll('.msg, .bubble, .message').length);
  log(after > seeded, 'the guest can send a message and get a reply', { before: seeded, after });

  // --- memory arrived with the account -------------------------------------
  const memories = await page.evaluate(async () => {
    const token = localStorage.getItem('wy_token') || '';
    const res = await fetch('/api/v1/memories', { headers: { Authorization: 'Bearer ' + token } });
    const body = await res.json();
    return body && body.data && Array.isArray(body.data.items) ? body.data.items.length : -1;
  });
  log(memories >= 2, 'the guest has memories to be recognised by', { memories });

  log(errors.length === 0, 'no console errors on the guest path', { errors: errors.slice(0, 3) });

  await browser.close();
}

try {
  await run();
} catch (err) {
  log(false, 'fatal during run', { err: String((err && err.stack) || err).slice(0, 400) });
}

console.log(`\n${failures === 0 ? 'DEMO OK' : 'DEMO FAILED'} — ${failures} failure(s)`);
process.exit(failures === 0 ? 0 : 1);
