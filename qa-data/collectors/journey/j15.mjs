import { createRequire } from 'node:module'; const { chromium } = createRequire('C:/AgenticFlow/agentic-flow-clone/aisurveleance/product/frontend/package.json')('playwright-core');
import fs from 'node:fs';
const b = await chromium.connectOverCDP('http://127.0.0.1:9224', { timeout: 120000 });
const page = b.contexts()[0].pages()[0]; page.setDefaultTimeout(90000);
const QS = JSON.parse(process.env.QS);
await page.getByRole('navigation').getByRole('link', { name: 'AI Assistant' }).click(); await page.waitForTimeout(3000);
const out = [];
for (const q of QS) {
  const before = (await page.innerText('main')).length;
  const box = page.locator('input[placeholder^="Ask"], textarea[placeholder^="Ask"]').first();
  await box.fill(q); await box.press('Enter');
  const t0 = Date.now(); let txt = '';
  for (let i = 0; i < 30; i++) { await page.waitForTimeout(3000); txt = await page.innerText('main'); if (txt.lastIndexOf(q) >= 0 && txt.length > before + 40 && Date.now() - t0 > 9000 && !/Thinking|Searching/.test(txt.slice(txt.lastIndexOf(q)))) break; }
  const k = txt.lastIndexOf(q); const ans = (k >= 0 ? txt.slice(k + q.length) : txt.slice(before)).replace(/\s+/g, ' ').trim().slice(0, 380);
  out.push({ q, secs: ((Date.now() - t0) / 1000).toFixed(0), ans }); console.log(`Q: ${q}\n  (${out.at(-1).secs}s) ${ans}\n`);
}
fs.writeFileSync(`shots_journey/answers_${process.env.TAG}.json`, JSON.stringify(out, null, 1));
await page.screenshot({ path: `shots_journey/15_${process.env.TAG}_assistant.png` });
await b.close();
