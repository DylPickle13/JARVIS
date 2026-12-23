import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
// Shared resolver supports managed/npm installs and strips npm prefix overrides.
const { jiti } = await import('../../tests/helpers/pi-import.mjs');
const { DaemonBrowserManager, BrowserRecoveryError } = await jiti.import(new URL('./daemon-browser-manager.ts', import.meta.url).pathname);
const { default: registerBrowser } = await jiti.import(new URL('./index.ts', import.meta.url).pathname);

test('client adds unique identities, preflights protocol, and serializes its calls', async t => {
  const dir = await mkdtemp(join(tmpdir(), 'browser-client-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  await writeFile(join(dir,'token'), 'test-token');
  const calls = [];
  let version = 2;
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    calls.push({ path: new URL(url).pathname, id: options.headers['x-jarvis-browser-session'] });
    await new Promise(resolve => setImmediate(resolve));
    return { ok: true, json: async () => ({ ok: true, result: { protocolVersion: version, pages: [] } }) };
  });
  const manager = () => new DaemonBrowserManager('http://127.0.0.1:1',join(dir,'token'));
  const a=manager(), b=manager();
  await Promise.all([a.open('about:blank'), a.click({x:1,y:2}), b.status()]);
  assert.notEqual(a.sessionId,b.sessionId);
  assert.deepEqual(calls.filter(c=>c.id===a.sessionId).map(c=>c.path),['/status','/open','/click']);
  assert.ok(calls.every(c=>c.id));
  version=1;
  const old=manager();
  await assert.rejects(old.open('about:blank'), /update\/restart/);
  assert.deepEqual(calls.filter(c=>c.id===old.sessionId).map(c=>c.path),['/status']);
});

test('tool registration scopes managers to Pi sessions and lifecycle releases handles', async t => {
  const tools = {}, hooks = {}, commands = {};
  registerBrowser({registerTool: tool => tools[tool.name]=tool, on:(event,fn)=>hooks[event]=fn, registerCommand:(name,c)=>commands[name]=c});
  const seen = [], released = [];
  t.mock.method(DaemonBrowserManager.prototype,'status',async function() { seen.push(this.sessionId); return {pages:[]}; });
  t.mock.method(DaemonBrowserManager.prototype,'close',async function(all) { released.push([this.sessionId,all]); });
  const ctx = id => ({sessionManager:{getSessionId:()=>id}});
  const call = id => tools.browser_status.execute('call',{},undefined,undefined,ctx(id));
  await call('A'); await call('A'); await call('B');
  assert.equal(seen[0],seen[1]); assert.notEqual(seen[0],seen[2]);
  await hooks.session_start({},ctx('C'));
  assert.equal(released.length,2);
  assert.ok(released.every(([,all])=>all===true));
  await call('A'); assert.notEqual(seen[0],seen[3]);
  await hooks.session_shutdown({},ctx('A'));
  assert.equal(released.length,3);
  assert.ok(tools.browser_tabs.parameters.properties.tabId);
});

test('client preserves typed recovery metadata without retrying a failed mutation', async t => {
  const dir=await mkdtemp(join(tmpdir(),'browser-client-recovery-'));
  t.after(()=>rm(dir,{recursive:true,force:true}));await writeFile(join(dir,'token'),'test-token');
  const calls=[];const recovery={mode:'verified-only',state:'draining',requiresSupervision:false};
  t.mock.method(globalThis,'fetch',async url=>{
    const path=new URL(url).pathname;calls.push(path);
    return path==='/status' ? {ok:true,json:async()=>({ok:true,result:{protocolVersion:2,pages:[]}})}
      : {ok:false,json:async()=>({ok:false,error:'Automatic recovery pending; do not repeat the action.',recovery})};
  });
  const client=new DaemonBrowserManager('http://127.0.0.1:1',join(dir,'token'));
  await assert.rejects(client.click({x:1,y:2}),error=>error instanceof BrowserRecoveryError&&error.recovery.state==='draining'&&!error.recovery.requiresSupervision);
  assert.deepEqual(calls,['/status','/click']);
});

// Fetch fake for tool-level tests: records paths/bodies, answers like the bridge.
async function toolFixture(t, { features = ['targets-v1', 'snapshot-v1', 'type-speed-v1'] } = {}) {
  const dir = await mkdtemp(join(tmpdir(), 'browser-tools-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  await writeFile(join(dir, 'token'), 'test-token');
  const previous = { url: process.env.PI_BROWSER_DAEMON_URL, token: process.env.PI_BROWSER_DAEMON_TOKEN_FILE, gap: process.env.PI_BROWSER_MIN_ACTION_GAP_MS };
  process.env.PI_BROWSER_DAEMON_URL = 'http://127.0.0.1:1';
  process.env.PI_BROWSER_DAEMON_TOKEN_FILE = join(dir, 'token');
  process.env.PI_BROWSER_MIN_ACTION_GAP_MS = '0';
  t.after(() => {
    for (const [key, value] of [['PI_BROWSER_DAEMON_URL', previous.url], ['PI_BROWSER_DAEMON_TOKEN_FILE', previous.token], ['PI_BROWSER_MIN_ACTION_GAP_MS', previous.gap]]) {
      if (value === undefined) delete process.env[key]; else process.env[key] = value;
    }
  });
  const calls = [];
  const state = { features };
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    const path = new URL(url).pathname;
    const body = options.body ? JSON.parse(options.body) : undefined;
    calls.push({ path, body });
    const result = path === '/status' || path === '/tabs' ? { protocolVersion: 2, features: state.features, pages: [] }
      : path === '/screenshot' ? { data: 'AAAA', mimeType: 'image/png', width: 1, height: 1, url: 'u', title: 't' }
      : path === '/type' ? { url: 'u', title: 't', typedCharacters: String(body.text).length, valueFormatted: true }
      : path === '/upload' ? { url: 'u', title: 't', files: [body.path], method: 'input' }
      : path === '/snapshot' ? { url: 'u', title: 't', snapshot: '- button "Go" [ref=e2]', chars: 22, truncated: false }
      : { url: 'u', title: 't', x: 1, y: 2 };
    return { ok: true, json: async () => ({ ok: true, result }) };
  });
  const tools = {};
  registerBrowser({ registerTool: tool => tools[tool.name] = tool, on: () => {}, registerCommand: () => {} });
  const ctx = { sessionManager: { getSessionId: () => `tools-${Math.random()}` } };
  const call = (name, params, signal) => tools[name].execute('call', params, signal, undefined, ctx);
  return { calls, call, state, tools };
}

test('new target parameters are never sent to a bridge that does not advertise them', async t => {
  const f = await toolFixture(t);
  f.state.features = undefined; // an older bridge omits the field entirely
  for (const [name, params] of [['browser_type', { text: 'x', ref: 'e5' }], ['browser_click', { label: 'Email' }], ['browser_type', { text: 'x', x: 1, y: 2 }], ['browser_type', { text: 'x', speed: 'human' }],
    ['browser_upload', { path: '/tmp/x', nth: 1 }], ['browser_key', { key: 'Tab', times: 3 }], ['browser_snapshot', {}]]) {
    await assert.rejects(f.call(name, params), /does not support .*No action performed/, name);
  }
  assert.ok(f.calls.every(c => c.path === '/status'), 'only status probes reached the old bridge');
  // Classic parameters still work against the same bridge.
  await f.call('browser_type', { text: 'x', selector: '#a' });
  await f.call('browser_key', { key: 'Tab', times: 1 });
  assert.deepEqual(f.calls.filter(c => c.path !== '/status').map(c => [c.path, c.body.times]), [['/type', undefined], ['/key', undefined]]);
  // After a bridge restart the refreshed status unlocks them.
  f.state.features = ['targets-v1', 'snapshot-v1'];
  await f.call('browser_type', { text: 'x', ref: 'e5' });
  assert.deepEqual(f.calls.at(-1), { path: '/type', body: { text: 'x', ref: 'e5' } });
});

test('typing speed is forwarded, and conflicts with delayMs before any bridge call', async t => {
  const f = await toolFixture(t);
  await assert.rejects(f.call('browser_type', { text: 'x', speed: 'fast', delayMs: 5 }), /not both.*No action performed/);
  assert.equal(f.calls.length, 0);
  await f.call('browser_type', { text: 'x', selector: '#a', speed: 'human' });
  assert.deepEqual(f.calls.at(-1), { path: '/type', body: { text: 'x', selector: '#a', speed: 'human' } });
});

test('screenshot:true returns the action and a screenshot in one tool call', async t => {
  const f = await toolFixture(t);
  const result = await f.call('browser_click', { x: 1, y: 2, screenshot: true });
  assert.deepEqual(f.calls.filter(c => c.path !== '/status').map(c => c.path), ['/click', '/screenshot']);
  assert.equal(f.calls.find(c => c.path === '/click').body.screenshot, undefined, 'screenshot flag stays client-side');
  assert.deepEqual(result.content.map(c => c.type), ['text', 'image']);
  const typed = await f.call('browser_type', { text: '2898923769', selector: '#phone' });
  assert.match(typed.content[0].text, /reformatted/);
});

test('fixed waits run locally (no bridge call, cancellable); selector waits still use the bridge', async t => {
  const f = await toolFixture(t);
  const started = Date.now();
  const result = await f.call('browser_wait', { ms: 30 });
  assert(Date.now() - started >= 25);
  assert.equal(f.calls.length, 0);
  assert.match(result.content[0].text, /Waited 30 ms/);
  const controller = new AbortController();
  const pending = f.call('browser_wait', { ms: 60000 }, controller.signal);
  controller.abort();
  await assert.rejects(pending, /cancelled/);
  await f.call('browser_wait', { ms: 5, text: 'Done', timeoutMs: 2000 });
  assert.deepEqual(f.calls.filter(c => c.path === '/wait').map(c => c.body), [{ text: 'Done', timeoutMs: 2000 }]);
});

test('tabIds closes several tabs one verified action at a time and reports failures', async t => {
  const f = await toolFixture(t);
  const result = await f.call('browser_tabs', { action: 'close', tabIds: [11, 12, 11] });
  assert.deepEqual(f.calls.filter(c => c.path === '/tabs').map(c => c.body), [{ action: 'close', tabId: 11 }, { action: 'close', tabId: 12 }]);
  assert.deepEqual(result.details.closed, [11, 12]);
  await assert.rejects(f.call('browser_tabs', { action: 'switch', tabIds: [1] }), /only supported with close or release/);
});

test('snapshot tool returns the text tree with refs', async t => {
  const f = await toolFixture(t);
  const result = await f.call('browser_snapshot', { selector: 'form' });
  assert.match(result.content[0].text, /\[ref=e2\]/);
  assert.deepEqual(f.calls.at(-1), { path: '/snapshot', body: { selector: 'form' } });
});

test('every browser tool executes against the bridge contract (smoke)', async t => {
  const f = await toolFixture(t);
  const cases = [
    ['browser_status', {}], ['browser_open', { url: 'example.com', screenshot: true }], ['browser_screenshot', { ref: 'e3' }],
    ['browser_screenshot', { selector: '#a', nth: 1, attachImage: false }], ['browser_snapshot', { ref: 'e2', depth: 2 }],
    ['browser_click', { role: 'button', name: 'Go', nth: 0 }], ['browser_type', { text: 'x', label: 'Name', clear: true, delayMs: 0, screenshot: true }],
    ['browser_upload', { path: '/tmp/x.pdf', label: 'Resume' }], ['browser_key', { key: 'ArrowDown', times: 2, screenshot: true }],
    ['browser_scroll', { direction: 'down', amount: 300, screenshot: true }], ['browser_wait', { selector: '#done', screenshot: true }],
    ['browser_extract', { selector: 'li' }], ['browser_tabs', { action: 'list' }], ['browser_tabs', { action: 'release', tabIds: [3] }],
    ['browser_close', {}],
  ];
  for (const [name, params] of cases) {
    const result = await f.call(name, params);
    assert.ok(result.content.length >= 1, name);
    if (params.screenshot) assert.equal(result.content.at(-1).type, 'image', name);
  }
  assert.deepEqual(f.calls.find(c => c.path === '/key').body, { key: 'ArrowDown', times: 2 });
  assert.deepEqual(f.calls.find(c => c.path === '/scroll').body, { direction: 'down', amount: 300 });
});
