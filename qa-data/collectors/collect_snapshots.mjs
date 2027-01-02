// Collect screen snapshots from a REAL running app (Playwright over its remote-debugging port) for `akhil qa --run`.
// Usage: QA_ROLE=ceo QA_PEOPLE_JSON=<outside repo> QA_OUT=<dir> node collect_snapshots.mjs [flowIds...]
// Logins are read from QA_PEOPLE_JSON (never from this repo, never printed). A snapshot is written only for a flow
// that really ran, so a skipped flow stays uncovered and the report says INCOMPLETE.
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';

const PW = process.env.QA_PLAYWRIGHT_PACKAGE || 'C:/AgenticFlow/agentic-flow-clone/aisurveleance/product/frontend/package.json';
const { chromium } = createRequire(PW)('playwright-core');
const ROLE_TAG = process.env.QA_ROLE || 'ceo';
const TAG_TO_ROLE = { ceo: 'ceo', sales: 'sales_manager', hr: 'hr', exec: 'sales_executive', fin: 'finance', admin: 'admin', owner: 'owner' };
const ROLE = TAG_TO_ROLE[ROLE_TAG] || ROLE_TAG;
const OUT = process.env.QA_OUT || './snapshots';
const PORT = process.env.QA_CDP_PORT || '9224';
const wanted = process.argv.slice(2);
fs.mkdirSync(path.join(OUT, 'shots'), { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// The app's first start can take a few minutes: keep trying to connect instead of giving up after 30 seconds.
let browser;
for (let attempt = 1; ; attempt++) {
  try { browser = await chromium.connectOverCDP(`http://127.0.0.1:${PORT}`, { timeout: 90000 }); break; }
  catch (e) { if (attempt >= 4) throw e; console.log('waiting for the app to be ready (attempt ' + attempt + ')'); await new Promise((r) => setTimeout(r, 15000)); }
}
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
  if (wants('F08') && ROLE === 'sales_executive') {
    const boxes = await page.evaluate(() => [...document.querySelectorAll('button,input,h1,h2,h3,label')].filter((e) => e.getBoundingClientRect().width > 0).map((e) => { const r = e.getBoundingClientRect(); return { name: (e.innerText || e.placeholder || e.tagName).slice(0, 40), x: r.x, y: r.y, w: r.width, h: r.height, kind: e.tagName === 'BUTTON' ? 'button' : e.tagName === 'INPUT' ? 'input' : 'text' }; }));
    // The 401 from /auth/me before anyone has signed in is the app asking "am I signed in?": expected, not a fault.
    await save('F08', 'Sign-in', { expect_content: true, elements: boxes, console: consoleLines.filter((l) => !/status of 401/.test(l)), network: badResponses.filter((r) => !(r.status === 401 && r.url.endsWith('/auth/me'))) });
  }
  const p = people[ROLE_TAG];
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
  try {
    if (!(await link('Insights').isVisible().catch(() => false))) return false;
    await link('Insights').click();
    // Either the Table picker appears or the page says there is no spreadsheet; anything else after 75 s is a skip, not a crash.
    const end = Date.now() + 75000;
    for (;;) {
      if (/No spreadsheet tables yet/.test(await body())) return false;
      if (await page.getByLabel('Table').isVisible().catch(() => false)) break;
      if (Date.now() > end) return false;
      await sleep(500);
    }
    await opt();
    await page.getByLabel('Your question').fill('What is the total Actual by Department?'); await page.getByRole('button', { name: 'Ask', exact: true }).click();
    await page.locator('svg text').first().waitFor({ timeout: 40000 }); await sleep(1500); insightsReady = true; return true;
  } catch (e) { console.log('Insights not usable:', String(e.message).split('\n')[0].slice(0, 120)); return false; }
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
      const forecast = page.getByRole('button', { name: /Forecast the next 3 periods/ });
      if (await forecast.count()) {
        await forecast.click(); const ctl = page.locator('#whatif');
        await ctl.waitFor({ timeout: 60000 }).catch(() => {});
        if (await ctl.count()) {
          const read = async () => (await page.locator('table').allInnerTexts()).join('|');
          const before = await read(); await ctl.focus(); for (let i = 0; i < 10; i++) await page.keyboard.press('ArrowRight'); await sleep(800);
          const after = await read();
          await save('F04', 'Insights', { selectors: [{ control: 'What if it comes in', before, after }] });
        } else await skip('F04', 'the forecast did not appear');
      } else await skip('F04', 'no Forecast button');
    }
  }
}
if (wants('F11')) {
  const alerts = await page.evaluate(async () => { try { const r = await fetch('/api/employee/contracts/active-alerts', { credentials: 'include' }); return r.ok ? await r.json() : null; } catch { return null; } });
  if (!Array.isArray(alerts)) await skip('F11', 'could not read the active alerts');
  else {
    const boxes = await page.evaluate(() => [...document.querySelectorAll('div')].filter((d) => /Expires in/.test(d.innerText || '') && d.children.length >= 2 && d.children.length <= 4 && (d.innerText || '').length < 400)
      .map((d) => d.innerText.split('\n').map((x) => x.trim()).filter(Boolean)));
    const popup_alerts = alerts.map((a) => {
      const box = boxes.find((lines) => lines.some((l) => l.includes(a.fileName)));
      return { fileName: a.fileName, minutes: a.minutesRemaining ?? Math.round(a.hoursRemaining * 60), urgency: a.urgency, heading: box ? box.find((l) => /Expires in/.test(l)) : null };
    });
    await save('F11', 'Contracts', { popup_alerts });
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
    await l.click();
    await page.locator('.react-flow__node').first().waitFor({ timeout: 60000 }).catch(() => {}); await sleep(1000);
    const nodes = await page.locator('.react-flow__node').evaluateAll((els) => els.map((e) => (e.innerText || '').split('\n')[0].trim()).filter(Boolean));
    if (nodes.length) await save('F05', 'Hierarchy', { hierarchy_views: { same_for_all: true, nodes: { [ROLE]: nodes } } });
    else await skip('F05', 'no organisation nodes found');
  } else await skip('F05', 'no hierarchy link');
}

const navTo = async (re) => { const l = page.getByRole('navigation').getByRole('link', { name: re }).first(); if (!(await l.count())) return false; await l.click(); await sleep(1500); return true; };
const navExact = async (n) => { const l = page.getByRole('navigation').getByRole('link', { name: n, exact: true }).first(); if (!(await l.count())) return false; await l.click(); await sleep(1500); return true; };
const closeAll = async () => { for (let i = 0; i < 3 && await page.locator('.overlay').first().isVisible().catch(() => false); i++) { await page.keyboard.press('Escape'); await sleep(400); } };

// F09 and F10: the Assign task form (HR). Junk must be refused, and "Assign to" must offer people.
if ((wants('F09') || wants('F10')) && ROLE === 'hr') {
  try {
    if (await navTo(/^Tasks$/) && await page.getByRole('button', { name: 'Assign task' }).count()) {
      await page.getByRole('button', { name: 'Assign task' }).click(); await sleep(1000);
      const options = await page.getByLabel('Assign to').locator('option').allInnerTexts().catch(() => []);
      const people = options.map((t) => t.trim()).filter((t) => t && !/^(Choose|Loading)/.test(t));
      if (wants('F10')) await save('F10', 'Tasks', { lists: [{ name: 'Assign to', items: people, expected_nonempty: true }] });
      if (wants('F09')) {
        const junk = '07-07-202778 08:59';
        await page.getByPlaceholder('Task name').fill('QA junk date check'); const field = page.getByPlaceholder('DD-MM-YYYY HH:mm'); await field.fill(junk); await sleep(600);
        const shown = await field.inputValue().catch(() => '');
        const accepted = await page.getByRole('button', { name: 'Assign', exact: true }).isEnabled().catch(() => false);
        await save('F09', 'Tasks', { text: 'Due ' + shown, inputs: [{ field: 'Due date', value: junk, accepted, should_reject: true }] });
      }
      await closeAll();
    } else { for (const f of ['F09', 'F10']) await skip(f, 'no Tasks page or Assign task button'); }
  } catch (e) { console.log('SKIPPED F09/F10 -', String(e.message).split(String.fromCharCode(10))[0].slice(0, 120)); await closeAll(); }
}

// F12: open a PDF in My Files (CEO: the role whose files include PDFs).
if (wants('F12') && ROLE === 'ceo') {
  try {
    if (await navTo(/My ?Files/i)) {
      await page.locator('tbody tr').first().waitFor({ timeout: 45000 }).catch(() => {});
      const row = page.locator('tbody tr', { hasText: /pdf/i }).first();
      if (await row.count()) {
        await row.getByRole('button', { name: 'View' }).click();
        const viewer = page.locator('.overlay').first();
        // The PDF renders after a spinner (pdf.js loads over the public link): wait up to 45 s for the page itself before judging.
        let rendered = false;
        for (let waited = 0; waited < 45000 && !rendered; waited += 1500) { await sleep(1500); rendered = (await viewer.locator('canvas, iframe, embed, object').count()) > 0 || /No preview is available|could not|failed|error/i.test(await viewer.innerText().catch(() => '')); }
        rendered = (await viewer.locator('canvas, iframe, embed, object').count()) > 0;
        const failed = /No preview is available|could not|failed|error/i.test(await viewer.innerText().catch(() => ''));
        await save('F12', 'My Files', { file_open: [{ type: 'pdf', opened: rendered && !failed }] });
        await closeAll();
      } else await skip('F12', 'no PDF in this role\'s files');
    } else await skip('F12', 'no My Files page');
  } catch (e) { console.log('SKIPPED F12 -', String(e.message).split(String.fromCharCode(10))[0].slice(0, 120)); await closeAll(); }
}

// F16: the Connections page loads and shows nothing about WhatsApp (removed 2026-12-16).
if (wants('F16')) {
  if (await link('Connections').isVisible().catch(() => false)) {
    await link('Connections').click(); await has(/Import from a link/);
    await save('F16', 'Connections', { forbidden_text: ['WhatsApp'] });
  } else await skip('F16', 'no Connections page for this role');
}
// F15: an answer with no evidence must say so and invent no figure (HR).
if (wants('F15') && ROLE === 'hr') {
  try {
    const q = 'what discount applies to our customers?'; const t = await ask(q);
    await save('F15', 'AI Assistant', { golden: { question: q, answer: t.slice(0, 1500), forbidden: ['10%', '10 %', '15%', '20%'] } });
  } catch (e) { console.log('SKIPPED F15 -', String(e.message).split(String.fromCharCode(10))[0].slice(0, 120)); }
}

// F13: every destructive control must ask first. SAFE: every non-GET request is blocked, so nothing can really be deleted;
// a click that tries to write with no question asked is recorded as "no confirmation".
if (wants('F13') && ROLE === 'admin') {
  const controls = []; let blocked = 0; let dialogSeen = false;
  const onDialog = (d) => { dialogSeen = true; d.dismiss().catch(() => {}); };
  page.on('dialog', onDialog);
  await page.route('**/api/**', (route) => { if (route.request().method() === 'GET') return route.continue(); blocked++; return route.abort(); });
  try {
    const names = await page.getByRole('navigation').getByRole('link').allInnerTexts();
    for (const name of [...new Set(names.map((n) => n.trim()).filter(Boolean))].slice(0, 14)) {
      if (!(await navExact(name))) continue;
      const buttons = page.getByRole('button', { name: /delete|remove|disconnect|deactivate|revoke|clear/i });
      const n = Math.min(await buttons.count(), 5);
      for (let i = 0; i < n; i++) {
        const b = buttons.nth(i); const label = (await b.innerText().catch(() => '')).trim().slice(0, 40); if (!label) continue;
        blocked = 0; dialogSeen = false;
        await b.click({ timeout: 5000 }).catch(() => {}); await sleep(900);
        const asked = dialogSeen || (await page.locator('.overlay').first().isVisible().catch(() => false) && /are you sure|confirm|cannot be undone|permanently|sure you want/i.test(await body()));
        if (asked) controls.push({ name: name + ': ' + label, destructive: true, confirmation: true });
        else if (blocked > 0) controls.push({ name: name + ': ' + label, destructive: true, confirmation: false });
        await closeAll();
      }
    }
  } catch (e) { console.log('F13 sweep stopped -', String(e.message).split(String.fromCharCode(10))[0].slice(0, 120)); }
  page.off('dialog', onDialog); await page.unroute('**/api/**').catch(() => {});
  if (controls.length) await save('F13', 'Settings', { controls }); else await skip('F13', 'no destructive control reacted');
}
console.log(`DONE role=${ROLE} snapshots=${written}`);
await browser.close().catch(() => {});
