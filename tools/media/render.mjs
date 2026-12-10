// node render.mjs jobs.json — jobs: [{lang, s, step, sub, out}], one PNG each (1920x1080)
import puppeteer from 'puppeteer-core';
import fs from 'node:fs';
import path from 'node:path';
const jobs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const dir = path.dirname(new URL(import.meta.url).pathname);
const browser = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', headless: 'new', args: ['--no-sandbox', '--hide-scrollbars'] });
const page = await browser.newPage();
await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
let cur = null;
for (const j of jobs) {
  if (cur !== j.lang) {
    await page.goto('file://' + path.join(dir, 'build', `scenes_${j.lang}.html`), { waitUntil: 'networkidle0' });
    await page.evaluate(() => document.fonts.ready);
    cur = j.lang;
  }
  await page.evaluate((s, step, sub) => window.show(s, step, sub), j.s, j.step, j.sub || '');
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: j.out });
}
await browser.close();
console.log('rendered', jobs.length);
