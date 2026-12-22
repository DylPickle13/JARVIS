import assert from 'node:assert/strict';
import test from 'node:test';
import { resolve } from 'node:path';
import { jiti } from './helpers/pi-import.mjs';

const { REAPER_QUERY_GUIDELINES: policy } = await jiti.import(resolve(import.meta.dirname, '../extensions/lib/reaper-query-policy.ts'));
const { default: registerBridge, registerReaperBridge, prepareReaperArguments } = await jiti.import(resolve(import.meta.dirname, '../extensions/58-reaper-bridge.ts'));
const { default: registerLazy } = await jiti.import(resolve(import.meta.dirname, '../extensions/99-lazy-tools.ts'));
const { default: registerSlim } = await jiti.import(resolve(import.meta.dirname, '../extensions/98-slim-provider-payload.ts'));

const tools = new Map();
// Registration only. No tool execution, SSH, REAPER, model, or device calls.
registerBridge({ registerTool: tool => tools.set(tool.name, tool) });
const resultText = result => result.content.map(part => part.text || '').join('\n');

function lazyFixture() {
  const definitions = new Map([...['read', 'ssh', 'jarvis_cron'], ...tools.keys()].map(name => [name, tools.get(name) || { name }]));
  const handlers = new Map();
  let active = [...definitions.keys()];
  const pi = {
    registerTool: tool => definitions.set(tool.name, tool),
    registerCommand() {},
    on: (name, handler) => { handlers.set(name, handler); },
    getAllTools: () => [...definitions.values()],
    getActiveTools: () => active,
    setActiveTools: names => { active = [...names]; },
  };
  registerLazy(pi);
  handlers.get('session_start')();
  return { loader: definitions.get('load_tools'), handlers };
}

function assertPolicy(text) {
  for (const line of policy) assert(text.includes(line), `missing REAPER guidance: ${line}`);
}

test('REAPER tools expose no host choice and keep the page budget beside the code parameter', () => {
  assert.deepEqual([...tools.keys()], ['reaper_ping', 'reaper_lua']);
  // The policy reaches the model once, in the playbook; not again as system rules.
  for (const tool of tools.values()) assert.equal(tool.promptGuidelines, undefined);
  assert.deepEqual(Object.keys(tools.get('reaper_ping').parameters.properties), ['timeoutSeconds', 'remoteDir']);
  assert.deepEqual(Object.keys(tools.get('reaper_lua').parameters.properties), ['code', 'timeoutSeconds', 'remoteDir']);
  for (const tool of tools.values()) assert.equal(tool.parameters.additionalProperties, false);
  assert.match(tools.get('reaper_lua').parameters.properties.code.description, /50 rows and 8 KiB/);
});

test('calls written against the old schema keep working only for the one REAPER host', () => {
  assert.deepEqual(prepareReaperArguments({ code: 'return 1', host: 'mac-mini-16' }), { code: 'return 1' });
  // Any other host is left in place, so the strict schema rejects the call.
  for (const host of ['master-chief', '-oProxyCommand=touch /tmp/x', 7]) {
    assert.deepEqual(prepareReaperArguments({ code: 'return 1', host }), { code: 'return 1', host });
  }
});

test('the bridge runs ssh against the fixed alias with options closed and Lua on stdin', async () => {
  const calls = [], registered = new Map();
  const exec = async (command, args, options) => { calls.push({ command, args, options }); return { code: 0, stdout: '{"ok":true}', stderr: '', killed: false }; };
  registerReaperBridge({ registerTool: tool => registered.set(tool.name, tool) }, exec);
  const result = await registered.get('reaper_lua').execute('id', { code: "return 'it''s'", remoteDir: "/tmp/qa runner's", timeoutSeconds: 5 });
  assert.equal(result.content[0].text, '{"ok":true}');
  const [{ command, args, options }] = calls;
  assert.equal(command, 'ssh');
  assert.deepEqual(args.slice(0, 4), ['-o', 'BatchMode=yes', '--', 'mac-mini-16']);
  assert.equal(args.length, 5);
  assert.match(args[4], /^cd '\/tmp\/qa runner'\\''s' && python3 -m reaper_bridge --timeout 5 'run' '-'$/);
  assert.equal(options.stdin, "return 'it''s'", 'Lua travels on stdin, never in the command line');
  assert.equal(options.timeout, 7000);

  const failing = new Map();
  registerReaperBridge({ registerTool: tool => failing.set(tool.name, tool) }, async () => ({ code: null, stdout: '', stderr: '', killed: true }));
  await assert.rejects(failing.get('reaper_ping').execute('id', {}), /Timed out after 12s/);
});

test('policy addresses the Actions-window trigger before serialization, not just display truncation', () => {
  const text = policy.join('\n');
  assert.match(text, /filter by track\/item\/FX\/action identity before enumeration/);
  assert.match(text, /page collections with explicit offsets and limits/);
  assert.match(text, /Filter the Actions list by the exact bridge name before inspecting at most 20 matching rows/);
  assert.match(text, /Never request `entire contents` of REAPER windows or the application/);
  assert.match(text, /select scalar names\/values rather than raw UI object lists/);
  assert.match(text, /cap each text field and the total serialized output to 8 KiB/);
  assert.match(text, /save them privately and print only their path and a brief summary, never the full stdout/);
});

test('bridge-unavailable guidance preserves owner authorization and unknown-write safeguards', () => {
  const text = policy.join('\n');
  assert.match(text, /timeout means the bridge is unavailable, not permission to launch REAPER/);
  assert.match(text, /change routing, start transport\/recording, or repeat a possibly completed write/);
  assert.match(text, /owner's existing authorization/);
});

test('explicit and repeated REAPER loading return the policy, including when schemas are already active', async () => {
  const { loader } = lazyFixture();
  const first = await loader.execute('inert', { groups: ['reaper'] });
  assertPolicy(resultText(first));
  assertPolicy(first.details.guidance);
  const repeated = await loader.execute('inert', { groups: ['reaper'] });
  assert.deepEqual(repeated.details.addedToolNames, []);
  assertPolicy(resultText(repeated));
  assert.match(resultText(repeated), /Do not save temporary task scripts for REAPER work/);
  assert.match(resultText(repeated), /Do not guess REAPER\/ReaScript API signatures/);
});

test('REAPER query guidance is absent from unrelated group loading and generic loader rules', async () => {
  const { loader } = lazyFixture();
  const result = await loader.execute('inert', { groups: ['cron'] });
  for (const line of policy) {
    assert(!resultText(result).includes(line));
    assert(!loader.promptGuidelines.includes(line));
  }
});

test('loading all groups retains the REAPER policy', async () => {
  const { loader } = lazyFixture();
  assertPolicy(resultText(await loader.execute('inert', { groups: ['all'] })));
});

test('provider slimming passes the REAPER schemas through untouched', () => {
  const handlers = new Map();
  registerSlim({ on: (name, handler) => handlers.set(name, handler) });
  const payload = { tools: [...tools.values()].map(tool => ({ name: tool.name, description: tool.description, parameters: tool.parameters })) };
  assert.deepEqual(handlers.get('before_provider_request')({ payload }).tools, payload.tools);
});
