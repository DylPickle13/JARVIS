// End-to-end checks of the serialized fixed actions against a REAL Chromium page:
// isolated headless shell, temporary profile, localhost fixture only. Never touches
// the owner's Chrome, the automation window or any account. Skips when Playwright's
// chromium-headless-shell is not installed:
//   node node_modules/playwright-core/cli.js install --no-remove chromium-headless-shell
import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import http from 'node:http';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createRequire } from 'node:module';
import { ExtensionBrowserBackend } from './extension-browser-backend.mjs';
import { isLocalActionFailure } from './action-policy.mjs';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright-core');
const ANCHOR_URL = 'chrome-extension://mmlmfjhmonkocbjadbfplnigmagldckm/connect.html#jarvis-automation-anchor-v2';

const FORM = `<!doctype html><title>Form</title>
<style>body{margin:0;font:16px sans-serif}.tall{height:1500px}#wrap{position:relative;display:inline-block}#overlay{position:absolute;inset:0}</style>
<main>
<label for=first>First name</label><input id=first>
<label for=phone>Phone</label><input id=phone type=tel>
<label for=email>Email</label><input id=email type=email>
<div role=group aria-label="Start date"><input id=mm aria-label=Month maxlength=2><input id=yyyy aria-label=Year maxlength=4></div>
<input id=upper aria-label=Shout>
<button type=button onclick="document.title='apply-0'">Apply now</button>
<button type=button onclick="document.title='apply-1'">Apply now</button>
<div id=wrap><button type=button id=covered onclick="document.title='covered-clicked'">Covered</button><div id=overlay></div></div>
<ul><li>alpha</li><li>beta</li></ul>
<input type=file id=resume style="display:none">
<button type=button onclick="document.getElementById('resume').click()">Upload Resume</button>
<a href="/next">Next page</a>
<div class=tall></div>
<div id=card style="width:200px;height:120px;background:#c00">Card</div>
</main>
<script>
phone.addEventListener('input',()=>{const d=phone.value.replace(/\\D/g,'').slice(0,10);phone.value=d.length===10?'('+d.slice(0,3)+') '+d.slice(3,6)+'-'+d.slice(6):d;});
mm.addEventListener('input',()=>{if(mm.value.length>=2) yyyy.focus();});
upper.addEventListener('input',()=>{upper.value=upper.value.toUpperCase();});
</script>`;

let browser;
try { browser = await chromium.launch({ headless: true }); } catch { browser = null; }
const skip = browser ? false : 'chromium-headless-shell not installed';

async function setup(t) {
  const server = http.createServer(async (req, res) => {
    if (req.url === '/next') await new Promise(r => setTimeout(r, 400)); // slower than the 250 ms settle
    res.writeHead(200, { 'content-type': 'text/html' });
    res.end(req.url === '/next' ? '<title>Next</title><h1>Arrived</h1>' : FORM);
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const base = `http://127.0.0.1:${server.address().port}`;
  const context = await browser.newContext({ viewport: { width: 1000, height: 600 } });
  t.after(async () => { await context.close(); server.close(); });
  const real = await context.newPage();
  // The relay patch answers the identity probe; emulate only that marker.
  const page = new Proxy(real, { get(target, key) {
    if (key === 'evaluate') return (fn, arg) => fn === '"JARVIS_INTERNAL_TAB_IDENTITY_V1"' ? Promise.resolve(JSON.stringify({ tabId: 7 })) : target.evaluate(fn, arg);
    const value = target[key];
    return typeof value === 'function' ? value.bind(target) : value;
  } });
  const anchor = { isClosed: () => false, url: () => ANCHOR_URL, evaluate: async () => JSON.stringify({ tabs: [{ tabId: 7, active: true }] }) };
  const seed = { context: () => ({ pages: () => [anchor, page], on: (event, fn) => context.on(event, fn) }) };
  const b = new ExtensionBrowserBackend({});
  b.prepare = async () => { b.connected = true; return { pages: [{ tabId: 7 }] }; };
  b.diagnostic = () => {};
  b.client = { callTool: async args => {
    // Exactly what the MCP code tool does: evaluate the serialized wrapper in a bare VM.
    const run = vm.runInNewContext(`(${args.arguments.code})`, {});
    return { content: [{ type: 'text', text: '### Result\n' + JSON.stringify(await run(seed)) }] };
  } };
  await b.handle('/tabs', { action: 'switch', tabId: 7 }, 'A');
  await b.handle('/open', { url: `${base}/form` }, 'A');
  const call = (path, body = {}) => b.handle(path, body, 'A');
  return { b, real, call, base };
}

test('snapshot refs, label/role/nth targets and verified typing work on a real page', { skip }, async t => {
  const { real, call } = await setup(t);
  const snap = await call('/snapshot', {});
  assert.match(snap.snapshot, /textbox "First name" \[ref=e\d+\]/);
  assert(!/^\s*- generic \[ref=[^\]]+\]:?\s*$/m.test(snap.snapshot), 'unnamed generic wrappers are compacted');
  const firstRef = snap.snapshot.match(/textbox "First name" \[ref=(e\d+)\]/)[1];
  const applyRefs = [...snap.snapshot.matchAll(/button "Apply now" \[ref=(e\d+)\]/g)].map(m => m[1]);
  assert.equal(applyRefs.length, 2);

  assert.equal((await call('/type', { ref: firstRef, text: 'Dylan', clear: true })).valueVerified, true);
  const phone = await call('/type', { label: 'Phone', text: '2898923769', clear: true, delayMs: 0 });
  assert.equal(phone.valueFormatted, true);
  const phoneKeys = await call('/type', { selector: '#phone', text: '2898923769', clear: true });
  assert.equal(phoneKeys.valueFormatted, true);
  assert.equal(await real.inputValue('#phone'), '(289) 892-3769');
  const month = await call('/type', { label: 'Month', text: '01', clear: true });
  assert.equal(month.focusMoved, true, 'auto-advancing segment accepted');
  await call('/type', { label: 'Year', text: '2021', clear: true });
  assert.deepEqual([await real.inputValue('#mm'), await real.inputValue('#yyyy')], ['01', '2021']);
  assert.equal((await call('/type', { label: 'Email', text: 'a@b.test' })).valueVerified, true, 'empty email append');

  // Key names and repeats: Backspace twice from the end of "Dylan".
  await call('/click', { label: 'First name' });
  await call('/key', { key: 'END' });
  await call('/key', { key: 'BACKSPACE', times: 2 });
  assert.equal(await real.inputValue('#first'), 'Dyl');
  assert.match((await call('/snapshot', { selector: 'main' })).snapshot, /textbox "First name"[^\n]*\[ref=e\d+\]: Dyl/);

  await call('/click', { ref: applyRefs[0] });
  assert.equal(await real.title(), 'apply-0');
  await call('/click', { role: 'button', name: 'Apply now', nth: 1 });
  assert.equal(await real.title(), 'apply-1');
  await assert.rejects(call('/click', { text: 'Apply now', exact: true }), e => /resolved to 2 elements/.test(e.message) && /nothing was clicked\. Pass nth/.test(e.message));
  await assert.rejects(call('/click', { selector: '#covered', timeoutMs: 600 }), e => /covered by div#overlay.*nothing was clicked/.test(e.message) && !isLocalActionFailure('/click', e.message));
  assert.equal(await real.title(), 'apply-1');
  // Neither failure fenced the session.
  await call('/click', { ref: applyRefs[0] });
  assert.equal(await real.title(), 'apply-0');
});

test('speed fast fills in one step; human sends real, unevenly timed keystrokes', { skip }, async t => {
  const { real, call } = await setup(t);
  await real.evaluate(() => { window.keys = []; document.addEventListener('keydown', e => window.keys.push([e.key, e.timeStamp])); });
  const text = 'Hello there, sir. Typing test.';
  assert.equal((await call('/type', { label: 'First name', text, clear: true, speed: 'fast' })).inputMethod, 'fill');
  assert.equal(await real.evaluate(() => window.keys.length), 0);
  const human = await call('/type', { label: 'First name', text, clear: true, speed: 'human' });
  assert.deepEqual([human.inputMethod, human.valueVerified], ['keyboard', true]);
  assert.equal(await real.inputValue('#first'), text);
  // clear:true empties the field with one Delete press before typing starts.
  const [cleared, ...keys] = await real.evaluate(() => window.keys);
  assert.equal(cleared[0], 'Delete');
  assert.equal(keys.map(([key]) => key).join(''), text);
  const times = keys.map(([, time]) => time);
  const gaps = times.slice(1).map((time, i) => time - times[i]);
  assert(Math.min(...gaps) >= 30, `keys arrive separately: ${Math.min(...gaps)}`);
  assert(Math.max(...gaps) - Math.min(...gaps) > 60, 'gaps are uneven');
  t.diagnostic(`human: ${(1000 * gaps.length / (times.at(-1) - times[0])).toFixed(1)} chars/s, gaps ${Math.round(Math.min(...gaps))}-${Math.round(Math.max(...gaps))} ms`);
  assert.equal((await call('/type', { label: 'Phone', text: '2898923769', clear: true, speed: 'human' })).valueFormatted, true);
});

test('uncertain typing fences mutations but still allows inspection, until reselection', { skip }, async t => {
  const { b, call } = await setup(t);
  await assert.rejects(call('/type', { label: 'Shout', text: 'abc', clear: true }), /JARVIS_INPUT_UNCERTAIN/);
  assert.equal(b.sessions.session('A').uncertain, true);
  assert.equal((await call('/screenshot', {})).mimeType, 'image/png');
  assert.match((await call('/snapshot', {})).snapshot, /textbox "Shout"[^\n]*\[ref=e\d+\]: ABC/);
  await assert.rejects(call('/click', { label: 'First name' }), /uncertain outcome[\s\S]*tabId:7/);
  await call('/tabs', { action: 'switch', tabId: 7 });
  await call('/click', { label: 'First name' });
});

test('extract joins matches; element screenshot below the fold; chooser upload; navigation settle', { skip }, async t => {
  const { real, call, base } = await setup(t);
  const extracted = await call('/extract', { selector: 'li' });
  assert.equal(extracted.text, 'alpha\n\nbeta'); assert.equal(extracted.matches, 2);

  const shot = await call('/screenshot', { selector: '#card' });
  assert.deepEqual([shot.width, shot.height], [200, 120]);

  const dir = await mkdtemp(join(tmpdir(), 'browser-upload-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const file = join(dir, 'resume.pdf');
  await writeFile(file, '%PDF-1.4 fixture');
  const uploaded = await call('/upload', { text: 'Upload Resume', exact: true, path: file });
  assert.equal(uploaded.method, 'filechooser');
  assert.equal(await real.evaluate(() => document.getElementById('resume').files[0]?.name), 'resume.pdf');

  const nav = await call('/click', { role: 'link', name: 'Next page' });
  assert.equal(nav.url, `${base}/next`);
  assert.equal(nav.title, 'Next', 'click waited for the slower navigation to commit');
});

// Runs in a child process: the MCP-owned headless browser outlives server.close().
const SETTLE_CHECK = `
import { createConnection } from '@playwright/mcp';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
const server = await createConnection({ browser: { browserName: 'chromium', isolated: true, launchOptions: { headless: true } }, snapshot: { mode: 'none' }, timeouts: { action: 10000, navigation: 60000, settle: 0, idle: 0 } });
const client = new Client({ name: 'settle-check', version: '1' });
const [clientTransport, serverTransport] = InMemoryTransport.createLinkedPair();
await server.connect(serverTransport); await client.connect(clientTransport);
await client.callTool({ name: 'browser_run_code_unsafe', arguments: { code: 'async (page) => 1' } });
const times = [];
for (let i = 0; i < 5; i++) {
  const started = Date.now();
  const result = await client.callTool({ name: 'browser_run_code_unsafe', arguments: { code: 'async (page) => 1' } });
  if (result.isError) throw new Error('snippet failed');
  times.push(Date.now() - started);
}
console.log(JSON.stringify(times));
process.exit(0);
`;

test('MCP code snippets no longer idle after running (settle 0 + bundle patch)', { skip }, async () => {
  const { execFile } = await import('node:child_process');
  const output = await new Promise((resolve, reject) => execFile(process.execPath, ['--input-type=module', '-e', SETTLE_CHECK],
    { cwd: new URL('.', import.meta.url).pathname, timeout: 60000 }, (error, stdout) => error ? reject(error) : resolve(stdout)));
  const times = JSON.parse(output.trim().split('\n').at(-1));
  assert.equal(times.length, 5);
  assert(Math.max(...times) < 250, `snippets still idle: ${times}`);
});

test.after(async () => { await browser?.close(); });
