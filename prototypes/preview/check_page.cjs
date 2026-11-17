// Load a built preview page in headless Chrome the way an artifact would, and check it.
//
//   node check_page.cjs <page dir> <screenshot dir>
//
// Serves <page dir>/index.html wrapped in a skeleton like the artifact viewer's, under a
// content security policy modelled on the artifact's (so a fetch() of embedded data fails
// here too, as it did in the real artifact). Checks light, dark and phone views for console
// errors, geometry that never loads, and sideways scrolling. Prints one JSON line; exits 1
// on any problem.
//
// Needs Playwright (no browser download) and a Chrome/Chromium binary in CHROMIUM.
// Playwright is found in TEARDOWN_DEPS or the teardown skill's node_modules; nothing from
// that skill is copied into this repo.

const path = require('path');
const http = require('http');
const fs = require('fs');

const deps = process.env.TEARDOWN_DEPS ||
  path.join(process.env.USERPROFILE || process.env.HOME, '.claude/skills/teardown/node_modules');
const { chromium } = require(path.join(deps, 'playwright'));

const [root, out] = process.argv.slice(2);
if (!root || !out) { console.error('usage: node check_page.cjs <page dir> <screenshot dir>'); process.exit(2); }

const CSP = "default-src 'none'; script-src 'unsafe-inline' https://cdnjs.cloudflare.com " +
  "https://cdn.jsdelivr.net https://unpkg.com; style-src 'unsafe-inline' https://fonts.googleapis.com; " +
  "font-src https://fonts.gstatic.com; img-src data: blob:; connect-src 'self'";
const SKELETON = '<!doctype html><html><head><meta charset="utf-8">' +
  '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">' +
  '<style>[hidden]{display:none!important}body{margin:0}</style></head><body>';

const server = http.createServer((req, res) => {
  const url = decodeURIComponent(req.url.split('?')[0]);
  if (url !== '/' && url !== '/index.html') { res.writeHead(404); res.end(); return; }
  fs.readFile(path.join(root, 'index.html'), 'utf8', (err, page) => {
    if (err) { res.writeHead(500); res.end(); return; }
    res.writeHead(200, { 'content-type': 'text/html', 'content-security-policy': CSP });
    res.end(SKELETON + page + '</body></html>');
  });
}).listen(0, async () => {
  const port = server.address().port;
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM,
    args: ['--use-angle=d3d11', '--ignore-gpu-blocklist'] });
  const results = [];
  for (const [name, width, height, scheme] of [
    ['desktop-light', 1400, 900, 'light'], ['desktop-dark', 1400, 900, 'dark'], ['phone', 400, 1600, 'light']]) {
    const page = await browser.newPage({ viewport: { width, height }, colorScheme: scheme, reducedMotion: 'reduce' });
    const errors = [];
    page.on('console', m => { if (m.type() === 'error' && !/favicon|status of 404/.test(m.text())) errors.push(m.text()); });
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(`http://127.0.0.1:${port}/`);
    const loaded = await page.waitForFunction(() => document.getElementById('loading').hidden, null, { timeout: 30000 })
      .then(() => true, () => false);
    const loadMessage = await page.evaluate(() => document.getElementById('loading').textContent);
    await page.waitForTimeout(600);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
    await page.screenshot({ path: path.join(out, `${name}.png`), fullPage: name === 'phone' });
    results.push({ view: name, loaded, errors, overflow, ...(loaded ? {} : { message: loadMessage }) });
    await page.close();
  }
  await browser.close();
  server.close();
  const ok = results.every(r => r.loaded && !r.errors.length && !r.overflow);
  console.log(JSON.stringify({ ok, results }));
  process.exit(ok ? 0 : 1);
});
