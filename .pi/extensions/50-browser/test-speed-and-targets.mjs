// Offline checks for the 2026-12 speed/target update: no idle MCP settle,
// ref/label/role/nth targets, snapshots, post-input settling, key names,
// known no-op failures and read-only inspection while fenced.
import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { extensionAction, ExtensionBrowserBackend, BRIDGE_FEATURES } from './extension-browser-backend.mjs';
import { normalizeKey, isNoOpFailure, isLocalActionFailure, failureKind } from './action-policy.mjs';
import { verifiedType } from './verified-input.mjs';
import { backgroundScroll, backgroundClick } from './background-input.mjs';

const ANCHOR_URL = 'chrome-extension://mmlmfjhmonkocbjadbfplnigmagldckm/connect.html#jarvis-automation-anchor-v2';

// A fake work page whose locators record how they were built.
function harness(extra = {}) {
  const log = [];
  const makeLocator = desc => ({
    desc,
    nth: i => makeLocator(`${desc}.nth(${i})`),
    first: () => makeLocator(`${desc}.first()`),
    focus: async () => log.push(['focus', desc]),
    count: async () => extra.count ?? 1,
    innerText: async () => `text of ${desc}`,
    allInnerTexts: async () => ['one', 'two'],
    evaluate: async (fn) => { log.push(['evaluate', desc]); return extra.isFileInput ?? false; },
    boundingBox: async () => ({x: 10, y: 500, width: 200, height: 300}),
    isVisible: async () => true,
    waitFor: async () => {},
    screenshot: () => assert.fail('element screenshot must not use the frame-bound Locator.screenshot'),
    click: () => assert.fail('Locator.click is frame-bound; use the frame-free click'),
    ariaSnapshot: async options => { log.push(['ariaSnapshot', desc, options]); return extra.snapshot ?? '- button "Go" [ref=e2]'; },
  });
  const page = {
    isClosed: () => false, url: () => 'https://fixture.test', title: async () => 'Fixture', bringToFront: async () => {},
    evaluate: async fn => typeof fn === 'string' ? JSON.stringify({tabId: 7}) : [1000, 600],
    locator: s => makeLocator(`css:${s}`),
    getByLabel: (l, o) => makeLocator(`label:${l}:${!!o?.exact}`),
    getByRole: (r, o) => makeLocator(`role:${r}:${o?.name ?? ''}:${!!o?.exact}`),
    getByText: (t, o) => makeLocator(`text:${t}:${!!o?.exact}`),
    mouse: {click: async (x, y) => log.push(['mouse', x, y])},
    keyboard: {press: async k => log.push(['press', k])},
    screenshot: async options => { log.push(['screenshot', options]); const b = Buffer.alloc(24); b.writeUInt32BE(options.clip ? 200 : 1000, 16); b.writeUInt32BE(options.clip ? 100 : 600, 20); return b; },
    ariaSnapshot: async options => { log.push(['ariaSnapshot', 'page', options]); return extra.snapshot ?? '- button "Go" [ref=e2]'; },
    waitForEvent: () => new Promise(() => {}),
    ...extra.page,
  };
  const anchor = {isClosed: () => false, url: () => ANCHOR_URL, evaluate: async () => JSON.stringify({tabs: [{tabId: 7, active: true}]})};
  const seed = {context: () => ({pages: () => [anchor, page]})};
  const clicks = [];
  const input = {scroll: backgroundScroll, click: async (p, target) => { clicks.push(target.desc); return {x: 5, y: 6}; }};
  const typed = [];
  const typeAction = async (p, b, timeout, focusTarget) => { typed.push({text: b.text, target: focusTarget?.desc}); return {typedCharacters: b.text.length, valueVerified: true}; };
  const run = (action, body = {}) => extensionAction(seed, action, {targetTabId: 7, ...body}, typeAction, input);
  return {page, log, clicks, typed, run};
}

test('idle MCP settle is configured off and the pinned bundle skips the zero wait', () => {
  const backend = readFileSync(new URL('./extension-browser-backend.mjs', import.meta.url), 'utf8');
  assert.match(backend, /timeouts:\{action:10000,navigation:60000,settle:0\}/);
  const require = createRequire(import.meta.url);
  const bundle = readFileSync(require.resolve('playwright-core/lib/coreBundle'), 'utf8');
  assert(bundle.includes('// JARVIS_NO_IDLE_SETTLE_V1\n    if (settleMs > 0)\n      await tab2.waitForTimeout(settleMs);'), 'run npm install (postinstall patch) in 50-browser');
  assert(bundle.includes('if (requests2.length && settleMs > 0)'));
});

test('key names are case-normalized; single characters keep their case', () => {
  for (const [input, output] of [['ENTER', 'Enter'], ['end', 'End'], ['TAB', 'Tab'], ['PAGEDOWN', 'PageDown'], ['pagedown', 'PageDown'],
    ['control+a', 'Control+a'], ['CTRL+SHIFT+TAB', 'Control+Shift+Tab'], ['esc', 'Escape'], ['C', 'C'], ['c', 'c'], ['2', '2'],
    ['+', '+'], ['Control++', 'Control++'], ['Meta+T', 'Meta+T'], ['ArrowDown', 'ArrowDown'], ['Space', 'Space'], ['f5', 'F5']]) {
    assert.equal(normalizeKey(input), output, input);
  }
});

test('only explicit no-op failures skip the fence; Playwright timeouts stay uncertain', () => {
  const noop = 'TimeoutError: click target not actionable within 10000ms (last check: covered by div); nothing was clicked';
  assert(isNoOpFailure(noop)); assert(!isLocalActionFailure('/click', noop)); assert.equal(failureKind(new Error(noop)), 'no-op-failure');
  for (const uncertain of ['TimeoutError: locator.click: Timeout 10000ms exceeded.', 'TimeoutError: page did not run the scroll within 8000ms; outcome uncertain',
    'JARVIS_INPUT_UNCERTAIN: field value did not match requested text; inspect before retrying']) {
    assert(!isNoOpFailure(uncertain)); assert(isLocalActionFailure(uncertain.includes('scroll') ? '/scroll' : '/click', uncertain), uncertain);
  }
});

test('ref, label, role+name and nth build the intended locator; text stays a click target only', async () => {
  const h = harness();
  await h.run('/click', {ref: 'e12'});
  await h.run('/click', {label: 'First name', exact: true});
  await h.run('/click', {role: 'button', name: 'Apply now', nth: 1});
  await h.run('/click', {text: 'Next'});
  await h.run('/click', {selector: '#go', nth: 0});
  assert.deepEqual(h.clicks, ['css:aria-ref=e12', 'label:First name:true', 'role:button:Apply now:false.nth(1)', 'text:Next:false', 'css:#go.nth(0)']);
  await h.run('/type', {text: 'Dylan', label: 'First name'});
  await h.run('/type', {text: 'typed, not a target'});
  await h.run('/type', {text: 'x', x: 40, y: 50});
  assert.deepEqual(h.typed, [{text: 'Dylan', target: 'label:First name:false'}, {text: 'typed, not a target', target: undefined}, {text: 'x', target: undefined}]);
  assert.deepEqual(h.log.filter(e => e[0] === 'mouse'), [['mouse', 40, 50]]);
  await assert.rejects(h.run('/type', {text: 'x', x: 40}), /Both x and y.*nothing was typed/);
});

test('invalid refs are rejected before any input', async () => {
  const h = harness();
  for (const ref of ['e1 >> css=body', 'button', '', 'f1x2']) {
    await assert.rejects(h.run('/click', {ref}), e => /Invalid ref.*No action performed/.test(e.message) && isNoOpFailure(e.message));
  }
  assert.deepEqual(h.clicks, []);
});

test('strict-mode click failures keep the element list and say nothing was clicked', async () => {
  const h = harness();
  const strict = harness({page: {}});
  strict.page.getByText = () => ({desc: 'text', nth: () => assert.fail()});
  const input = {click: async () => { throw new Error('locator.evaluate: Error: strict mode violation: getByText(\'Apply now\') resolved to 2 elements:\n    1) <a>Apply now</a>\n    2) <button>Apply now</button>'); }};
  const anchor = {isClosed: () => false, url: () => ANCHOR_URL, evaluate: async () => JSON.stringify({tabs: [{tabId: 7, active: true}]})};
  const seed = {context: () => ({pages: () => [anchor, strict.page]})};
  await assert.rejects(extensionAction(seed, '/click', {targetTabId: 7, text: 'Apply now'}, verifiedType, input),
    e => /2\) <button>Apply now/.test(e.message) && /nothing was clicked\. Pass nth/.test(e.message) && !isLocalActionFailure('/click', e.message));
  assert.deepEqual(h.clicks, []);
});

test('extract joins every selector match instead of failing strict mode', async () => {
  const h = harness({count: 2});
  const result = await h.run('/extract', {selector: 'li'});
  assert.equal(result.text, 'one\n\ntwo'); assert.equal(result.matches, 2);
  const single = await harness().run('/extract', {selector: 'main'});
  assert.equal(single.text, 'text of css:main'); assert.equal(single.matches, undefined);
});

test('element screenshots scroll by script and clip the viewport (no frame-bound stability wait)', async () => {
  const h = harness();
  const result = await h.run('/screenshot', {selector: '#card'});
  const shot = h.log.find(e => e[0] === 'screenshot')[1];
  assert.deepEqual(shot.clip, {x: 10, y: 500, width: 200, height: 100}); // clipped to the 600px viewport
  assert.deepEqual(h.log.find(e => e[0] === 'evaluate'), ['evaluate', 'css:#card.first()']);
  assert.equal(result.width, 200);
  const full = harness();
  await full.run('/screenshot', {});
  assert.equal(full.log.find(e => e[0] === 'screenshot')[1].clip, undefined);
});

test('snapshot uses AI mode, drops unnamed generic wrappers, scopes and truncates', async () => {
  const snapshot = ['- main [ref=e1]:', '  - generic [ref=e2]:', '    - textbox "First name" [ref=e3]: Dylan', '  - generic [ref=e4]', '  - generic "Named" [ref=e5]'].join('\n');
  const h = harness({snapshot});
  const result = await h.run('/snapshot', {});
  assert.equal(result.snapshot, ['- main [ref=e1]:', '    - textbox "First name" [ref=e3]: Dylan', '  - generic "Named" [ref=e5]'].join('\n'));
  assert.equal(h.log[0][1], 'page'); assert.equal(h.log[0][2].mode, 'ai');
  const raw = await h.run('/snapshot', {compact: false, selector: 'form', depth: 3});
  assert.equal(raw.snapshot, snapshot);
  assert.deepEqual(h.log[1].slice(0, 2), ['ariaSnapshot', 'css:form']); assert.equal(h.log[1][2].depth, 3);
  const big = await harness({snapshot: 'x'.repeat(5000)}).run('/snapshot', {maxChars: 1000});
  assert.equal(big.snapshot.length, 1000); assert.equal(big.truncated, true); assert.equal(big.chars, 5000);
});

test('upload uses the frame-free click for choosers and refuses an ambiguous explicit selector', async () => {
  const h = harness({count: 2});
  await assert.rejects(h.run('/upload', {selector: 'input[type=file]', paths: ['/tmp/a.pdf'], uploadFiles: []}), /matched 2 elements; no file was uploaded/);
  assert.deepEqual(h.clicks, []);
  const chooser = harness({page: {waitForEvent: async () => ({element: () => ({evaluate: async () => {}})})}});
  const result = await chooser.run('/upload', {text: 'Upload Resume', paths: ['/tmp/a.pdf'], uploadFiles: []});
  assert.equal(result.method, 'filechooser'); assert.deepEqual(chooser.clicks, ['text:Upload Resume:false']);
});

test('key repeats are bounded and settle once', async () => {
  const h = harness();
  const result = await h.run('/key', {key: 'ArrowDown', times: 3});
  assert.deepEqual(h.log.filter(e => e[0] === 'press'), [['press', 'ArrowDown'], ['press', 'ArrowDown'], ['press', 'ArrowDown']]);
  assert.equal(result.times, 3);
  const capped = harness();
  await capped.run('/key', {key: 'Tab', times: 500});
  assert.equal(capped.log.filter(e => e[0] === 'press').length, 50);
});

test('post-input settle waits for a click-started navigation on Node-side timers only', async () => {
  const listeners = {}, waits = [], loads = [];
  const main = {name: 'main'};
  const page = {
    on: (ev, fn) => { listeners[ev] = fn; }, off: ev => { delete listeners[ev]; }, mainFrame: () => main,
    waitForTimeout: async ms => { waits.push(ms); if (waits.length === 2) listeners.framenavigated?.(main); },
    waitForLoadState: async (state, options) => loads.push([state, options.timeout > 0]),
  };
  const h = harness({page});
  h.page.mouse.click = async () => listeners.request({isNavigationRequest: () => true, frame: () => main});
  await h.run('/click', {x: 1, y: 2});
  assert.deepEqual(waits, [250, 100]); assert.deepEqual(loads, [['domcontentloaded', true]]);
  assert.deepEqual(Object.keys(listeners), [], 'listeners removed');
  // No navigation: just the short settle.
  waits.length = 0; loads.length = 0;
  h.page.mouse.click = async () => listeners.request({isNavigationRequest: () => false, frame: () => main});
  await h.run('/click', {x: 1, y: 2});
  assert.deepEqual(waits, [250]); assert.deepEqual(loads, []);
});

test('serialized wrapper still runs in a bare VM with the new helpers (no module scope leaks)', async () => {
  const h = harness();
  const b = new ExtensionBrowserBackend({});
  b.prepare = async () => { b.connected = true; return {pages: [{tabId: 7}]}; };
  b.diagnostic = () => {};
  const anchor = {isClosed: () => false, url: () => ANCHOR_URL, evaluate: async () => JSON.stringify({tabs: [{tabId: 7, active: true}]})};
  const seed = {context: () => ({pages: () => [anchor, h.page]})};
  b.client = {callTool: async args => {
    const run = vm.runInNewContext(`(${args.arguments.code})`, {});
    return {content: [{type: 'text', text: '### Result\n' + JSON.stringify(await run(seed))}]};
  }};
  await b.handle('/tabs', {action: 'switch', tabId: 7}, 'A');
  const snap = await b.handle('/snapshot', {}, 'A');
  assert.equal(snap.snapshot, '- button "Go" [ref=e2]');
  await b.handle('/key', {key: 'ENTER'}, 'A');
  assert.deepEqual(h.log.filter(e => e[0] === 'press'), [['press', 'Enter']]);
});

test('status advertises features; fenced sessions may inspect but not mutate, and get the tabId to reselect', async () => {
  const b = new ExtensionBrowserBackend({});
  const inventory = {pages: [{tabId: 7}]};
  b.prepare = async () => { b.connected = true; return inventory; };
  const calls = [];
  b.callAction = async (path, body) => { calls.push(path); if (path === '/type') throw new Error('JARVIS_INPUT_UNCERTAIN: field value did not match requested text; inspect before retrying'); return {url: 'u', title: 't'}; };
  const status = await b.handle('/status', {}, 'A');
  assert.deepEqual(status.features, BRIDGE_FEATURES);
  await b.handle('/tabs', {action: 'switch', tabId: 7}, 'A');
  await assert.rejects(b.handle('/type', {text: 'x'}, 'A'), /JARVIS_INPUT_UNCERTAIN/);
  assert.equal(b.sessions.session('A').uncertain, true);
  for (const path of ['/screenshot', '/snapshot', '/extract', '/wait']) await b.handle(path, {}, 'A');
  await assert.rejects(b.handle('/click', {x: 1, y: 1}, 'A'), /uncertain outcome[\s\S]*browser_tabs\(\{action:"switch", tabId:7\}\)/);
  await b.handle('/tabs', {action: 'switch', tabId: 7}, 'A');
  await b.handle('/click', {x: 1, y: 1}, 'A');
  assert.deepEqual(calls.filter(p => p === '/click').length, 1);
});

test('a known no-op click failure leaves the session usable without reselection', async () => {
  const b = new ExtensionBrowserBackend({});
  b.prepare = async () => { b.connected = true; return {pages: [{tabId: 7}]}; };
  let first = true;
  b.callAction = async path => {
    if (path === '/click' && first) { first = false; throw new Error('TimeoutError: click target not actionable within 10000ms (last check: not visible); nothing was clicked'); }
    return {url: 'u', title: 't', x: 1, y: 1};
  };
  await b.handle('/tabs', {action: 'switch', tabId: 7}, 'A');
  await assert.rejects(b.handle('/click', {selector: '#x'}, 'A'), /nothing was clicked/);
  assert.equal(b.sessions.session('A').uncertain, false);
  assert.equal(b.lastFailure.kind, 'no-op-failure');
  await b.handle('/click', {selector: '#x'}, 'A');
});

test('real backgroundClick is still the default click implementation', () => {
  const backend = readFileSync(new URL('./extension-browser-backend.mjs', import.meta.url), 'utf8');
  assert.match(backend, /click:\(\$\{backgroundClick\.toString\(\)\}\)/);
  assert.equal(typeof backgroundClick, 'function');
});
