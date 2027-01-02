import { createRequire } from 'node:module'; const { chromium } = createRequire('C:/AgenticFlow/agentic-flow-clone/aisurveleance/product/frontend/package.json')('playwright-core');
const b = await chromium.connectOverCDP('http://127.0.0.1:9226', { timeout: 120000 });
const page = b.contexts()[0].pages()[0]; page.setDefaultTimeout(90000);
await page.locator('input').first().fill(process.env.CODE); await page.waitForTimeout(500);
await page.getByRole('button', { name: /Verify and send request/ }).click();
await page.waitForTimeout(8000);
await page.screenshot({ path: 'shots_journey/03_after_verify.png' });
console.log((await page.innerText('body')).slice(-450));
await b.close();
