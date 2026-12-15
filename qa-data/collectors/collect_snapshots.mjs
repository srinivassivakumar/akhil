// Collect screen snapshots from a REAL running app (Playwright over its remote-debugging port) for `akhil qa --run`.
// Usage: QA_ROLE=ceo QA_PEOPLE_JSON=<outside repo> QA_OUT=<dir> node collect_snapshots.mjs [flowIds...]
// Logins are read from QA_PEOPLE_JSON (never from this repo, never printed). A snapshot is written only for a flow
// that really ran, so a skipped flow stays uncovered and the report says INCOMPLETE.
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';

const PW = process.env.QA_PLAYWRIGHT_PACKAGE || 'C:/AgenticFlow/agentic-flow-clone/aisurveleance/product/frontend/package.json';
const { chromium } = createRequire(PW)('playwright-core');
const ROLE = process.env.QA_ROLE || 'ceo';
const OUT = process.env.QA_OUT || './snapshots';
const PORT = process.env.QA_CDP_PORT || '9224';
const wanted = process.argv.slice(2);
fs.mkdirSync(path.join(OUT, 'shots'), { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await chromium.connectOverCDP(`http://127.0.0.1:${PORT}`);
const page = browser.contexts()[0].pages().filter((p) => !p.url().startsWith('devtools'))[0];
page.setDefaultTimeout(60000);
let consoleLines = [];
let badResponses = [];
page.on('console', (m) => { if (m.type() === 'error') consoleLines.push(m.text().slice(0, 200)); });
page.on('response', (r) => { if (r.status() >= 400 && r.url().includes('/api/')) badResponses.push({ url: new URL(r.url()).pathname, status: r.status() }); });
let requestCount = 0;
page.on('request', (r) => { if (r.url().includes('/api/')) requestCount++; });

const body = async () => (await page.locator('body').innerText()).replace(/[ \t]+/g, ' ').trim();
const link = (n) => page.getByRole('navigation').getByRole('link', { name: n, exact: true });
const has = async (re, t = 60000) => { const end = Date.now() + t; for (;;) { const x = await body(); if (re.test(x)) return x; if (Date.now() > end) throw new Error('missing ' + re); await sleep(500); } };
const wants = (id) => wanted.length === 0 || wanted.includes(id);
let written = 0;

async function save(flow, screen, extra) {
  const shot = path.join(OUT, 'shots', `${flow}_${ROLE}.png`);
  await page.screenshot({ path: shot }).catch(() => {});
  const snap = { flow, role: ROLE, screen, text: await body(), console: consoleLines, network: badResponses, screenshots: [shot], ...extra };
  fs.writeFileSync(path.join(OUT, `${flow}_${ROLE}.json`), JSON.stringify(snap, null, 1));
  consoleLines = []; badResponses = []; written++;
  console.log('WROTE', flow, ROLE, screen);
}
async function skip(flow, why) { console.log('SKIPPED', flow, '-', why); }

// Sign in (the app may show an offline page first; Try again fixes it).
const people = Object.fromEntries(JSON.parse(fs.readFileSync(process.env.QA_PEOPLE_JSON, 'utf8')).map((p) => [p.tag, p]));
for (let i = 0; i < 60; i++) {
  if (page.url().includes('offline')) await page.getByRole('button', { name: 'Try again' }).click().catch(() => {});
  if (await page.locator('input[type=password]').first().isVisible().catch(() => false)) break;
  if (await page.getByRole('button', { name: 'Sign out' }).isVisible().catch(() => false)) break;
  await sleep(2000);
}
if (await page.locator('input[type=password]').first().isVisible().catch(() => false)) {
  const p = people[ROLE];
  await page.locator('input[type=email], input[name=email]').first().fill(p.email);
  await page.locator('input[type=password]').fill(p.pw);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Sign out' }).waitFor();
}
for (let i = 0; i < 3 && await page.locator('.overlay').first().isVisible().catch(() => false); i++) { await page.keyboard.press('Escape'); await sleep(400); }
consoleLines = []; badResponses = [];

async function ask(q) {
  await link('AI Assistant').click();
  await page.getByRole('button', { name: '+ Open new session' }).click().catch(() => {});
  const box = page.getByRole('textbox').last(); await box.fill(q); await page.keyboard.press('Enter');
  const end = Date.now() + 90000;
  for (;;) { const x = await body(); const i = x.lastIndexOf(q.slice(0, 20)); const after = i >= 0 ? x.slice(i + q.length) : ''; if (after && !/Thinking/.test(after) && after.trim().length > 3) return after.trim(); if (Date.now() > end) throw new Error('no answer'); await sleep(500); }
}
const nameList = (t) => [...new Set((t.match(/\b[A-Z][a-z]+ [A-Z][a-z]+\b/g) || []).filter((n) => !/^(Sales|Chief|Human|Finance|Account|Total|Thinking|Open New)/.test(n)))];

if (wants('F01') && ROLE === 'ceo') {
  const q = 'what are the names of 6 active employee ?'; const t = await ask(q);
  await save('F01', 'AI Assistant', { answers: [{ question: q, text: t.slice(0, 1500), count: 6, names: nameList(t) }] });
}
if (wants('F01') && ROLE === 'ceo') {
  // The same question in three wordings must not be answered in one and refused in another.
  const variants = [];
  for (const q of ['how many employees are there?', 'how many employee do company have?', 'How many employee are their?']) {
    const t = await ask(q); const n = (t.match(/\d+/) || [''])[0];
    variants.push({ question: q, facts: n ? [n] : [], refused: /couldn't find|could not find|cannot find|no relevant/i.test(t) });
  }
  await save('F01v', 'AI Assistant', { variants });
}
if (wants('F02') && ROLE === 'ceo') {
  const q = 'what is the sales manager name ?'; const t = await ask(q);
  await save('F02', 'AI Assistant', { golden: { question: q, answer: t.slice(0, 1500), required: ['Rahul Mehta', 'Sales Manager'] } });
}

const opt = async () => { const o = await page.getByLabel('Table').locator('option').filter({ hasText: 'Budget_vs_Actual_2026.xlsx' }).first().textContent(); await page.getByLabel('Table').selectOption({ label: o.trim() }); };
let insightsReady = false;
async function openInsights() {
  if (insightsReady) return true;
  if (!(await link('Insights').isVisible().catch(() => false))) return false;
  await link('Insights').click(); await sleep(2500);
  if (/No spreadsheet tables yet/.test(await body())) return false;
  await page.getByLabel('Table').waitFor(); await opt();
  await page.getByLabel('Your question').fill('What is the total Actual by Department?'); await page.getByRole('button', { name: 'Ask', exact: true }).click();
  await page.locator('svg text').first().waitFor(); await sleep(1500); insightsReady = true; return true;
}
if (wants('F07') || wants('F03') || wants('F04')) {
  if (!(await openInsights())) { for (const f of ['F03', 'F04', 'F07']) await skip(f, 'no Insights or no spreadsheet for this role'); }
  else {
    if (wants('F07')) { const labels = await page.locator('svg text').evaluateAll((els) => els.map((e) => (e.textContent || '').trim()).filter(Boolean)); await save('F07', 'Insights', { labels }); }
    if (wants('F03')) {
      const before = await body(); const before_req = requestCount;
      const bar = page.locator('g.chart-bar').first();
      if (await bar.count()) { await bar.click(); await sleep(1500); const after = await body();
        await save('F03', 'Insights', { clicks: [{ target: 'chart bar 1', text_changed: after !== before, requests: requestCount - before_req }] }); }
      else await skip('F03', 'no chart bars found');
      for (let i = 0; i < 3 && await page.locator('.overlay').first().isVisible().catch(() => false); i++) { await page.keyboard.press('Escape'); await sleep(400); }
    }
    if (wants('F04')) {
      const ctl = page.locator('input[type=range]').first();
      if (await ctl.count()) {
        const read = async () => (await page.locator('table').allInnerTexts()).join('|');
        const before = await read(); await ctl.focus(); await page.keyboard.press('ArrowRight'); await page.keyboard.press('ArrowRight'); await sleep(800);
        const after = await read();
        await save('F04', 'Insights', { selectors: [{ control: 'What if it comes in', before, after }] });
      } else await skip('F04', 'what-if control not found on the Insights page');
    }
  }
}
if (wants('F06')) {
  if (await link('Time machine').isVisible().catch(() => false)) {
    await link('Time machine').click(); await has(/Go back in time/);
    const group = await page.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find((x) => /Go back in time/.test(x.textContent || ''));
      let row = b.parentElement; while (row && row.querySelectorAll('input,select').length < 2) row = row.parentElement;
      const items = [b, ...row.querySelectorAll('input,select')].map((e) => e.getBoundingClientRect());
      return items.map((r) => ({ y: r.y, h: r.height }));
    });
    await save('F06', 'Time machine', { align_groups: [{ label: 'Time machine row', tolerance: 6, elements: group }] });
  } else await skip('F06', 'no Time machine for this role');
}
if (wants('F05')) {
  const l = page.getByRole('link', { name: /hierarchy/i }).first();
  if (await l.count()) {
    await l.click(); await sleep(2500);
    const nodes = await page.locator('.react-flow__node').evaluateAll((els) => els.map((e) => (e.innerText || '').split('\n')[0].trim()).filter(Boolean));
    if (nodes.length) await save('F05', 'Hierarchy', { hierarchy_views: { same_for_all: true, nodes: { [ROLE]: nodes } } });
    else await skip('F05', 'no organisation nodes found');
  } else await skip('F05', 'no hierarchy link');
}
console.log(`DONE role=${ROLE} snapshots=${written}`);
await browser.close().catch(() => {});
