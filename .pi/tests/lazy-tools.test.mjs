import assert from 'node:assert/strict';
import test from 'node:test';
import { piRuntimeRoot } from '../scripts/pi-runtime.mjs';
import { readFileSync } from 'node:fs';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { jiti } from './helpers/pi-import.mjs';

const root = fileURLToPath(new URL('../../', import.meta.url));
const imported = await jiti.import(join(root, '.pi/extensions/99-lazy-tools.ts'));
const registerLazy = imported.default;
const { ALWAYS_ON_TOOLS, TOOL_GROUPS, GROUP_SUMMARIES, GROUP_GUIDANCE } = imported;
const groups = ['memory', 'operation_jarvis', 'github', 'google', 'cron', 'reaper', 'browser'];
const optionalNames = Object.values(TOOL_GROUPS).flat();

// Registration and activation only: no real optional tool, model or device runs.
function fixture() {
  const tools = new Map([...['read', 'bash', 'edit', 'write', 'grep', 'find', 'ls', 'ssh',
    'web_search', 'fetch_content', 'get_search_content', 'notify', 'intercom', 'codemode'], ...optionalNames]
    .map(name => [name, { name }]));
  const handlers = new Map(), commands = new Map(), messages = [];
  let active = [...tools.keys()];
  const pi = {
    registerTool: tool => tools.set(tool.name, tool),
    registerCommand: (name, command) => commands.set(name, command),
    on: (name, handler) => { handlers.set(name, handler); return () => handlers.delete(name); },
    getAllTools: () => [...tools.values()],
    getActiveTools: () => [...active],
    setActiveTools: names => { active = [...new Set(names)].filter(name => tools.has(name)); },
    sendMessage: message => messages.push(message),
  };
  registerLazy(pi);
  handlers.get('session_start')();
  return { pi, commands, messages, handlers, loader: tools.get('load_tools') };
}

// The real tool definitions, registered by their extensions against an inert
// API. Nothing is executed: no SSH, device, browser or network call.
async function realTools() {
  const tools = new Map();
  const pi = new Proxy({}, { get: (_target, key) => {
    if (key === 'registerTool') return tool => tools.set(tool.name, tool);
    if (key === 'getAllTools') return () => [...tools.values()];
    if (key === 'getActiveTools') return () => [];
    if (key === 'events') return { on: () => () => {}, emit: () => {} };
    return () => undefined;
  } });
  for (const file of ['10-jarvis-cron.ts', '30-google-access.ts', '35-memory.ts', '44-notify.ts', '45-jarvis.ts',
    '48-jarvis-security.ts', '50-browser/index.ts', '55-ssh-exec.ts', '56-github-cli.ts', '58-reaper-bridge.ts', '99-lazy-tools.ts']) {
    (await jiti.import(join(root, '.pi/extensions', file))).default(pi);
  }
  return tools;
}

const resultText = result => result.content.map(part => part.text || '').join('\n');

test('owner-requested standalone CLI is allowed while safety guidance remains intact', async () => {
  const { loader } = fixture();
  const result = await loader.execute('inert', { groups: ['operation_jarvis'] });
  const prompt = loader.promptGuidelines.join('\n');
  const playbook = resultText(result);
  // Household specifics arrive with the playbook, not in every session's rules.
  assert.match(playbook, /Owner-requested standalone CLI diagnosis\/commissioning is allowed/);
  assert.match(playbook, /confirmation, identity, locking, privacy and unknown-write safeguards intact/);
  assert.match(playbook, /Files\/shell\/SSH\/web remain allowed for JARVIS integration diagnosis\/maintenance/);
  assert.match(playbook, /Unknown write outcome means stop, inspect, never replay/);
  assert.match(playbook, /never expose raw rules, credentials or media/);
  assert(!/D235|standalone CLI/.test(prompt));
  for (const guidance of [prompt, playbook]) {
    assert(!/operate devices only through its tools|household control, not shell\/SSH/.test(guidance));
  }
  assert.match(prompt, /bypass safety gates or claim actions without tool results/);
});

test('always-on load rules name each group and keep local git and code work out of them', () => {
  const { loader } = fixture();
  const prompt = loader.promptGuidelines.join('\n');
  for (const group of ['reaper', 'github', 'google', 'cron', 'operation_jarvis', 'browser']) assert(prompt.includes(`\`${group}\``), group);
  assert.match(prompt, /Commit\/push and other local git stay in bash/);
  assert.match(prompt, /Debugging or editing JARVIS code and services needs no group/);
  assert.match(prompt, /never bash gh/);
  assert.match(prompt, /call `jarvis_cron` before any file search/);
  assert.match(prompt, /Codemode: load groups before scripting/);
  assert(prompt.length < 1200, `always-on load rules grew to ${prompt.length} characters`);
});

test('group registry is consistent and every optional tool is really registered', async () => {
  assert.deepEqual(Object.keys(TOOL_GROUPS), groups);
  assert.deepEqual(Object.keys(GROUP_SUMMARIES).sort(), [...groups].sort());
  assert.deepEqual(Object.keys(GROUP_GUIDANCE).sort(), [...groups].sort());
  assert.equal(new Set(optionalNames).size, optionalNames.length, 'a tool belongs to exactly one group');
  for (const name of optionalNames) assert(!ALWAYS_ON_TOOLS.includes(name), `${name} is both always-on and optional`);
  const tools = await realTools();
  for (const name of [...optionalNames, 'ssh', 'notify', 'load_tools']) assert(tools.has(name), `${name} is not registered by any extension`);
  for (const name of tools.keys()) {
    assert(optionalNames.includes(name) || ALWAYS_ON_TOOLS.includes(name), `${name} is registered but neither always-on nor in a group`);
  }
});

test('optional tools add nothing to the system prompt; their guidance is the playbook', async () => {
  const tools = await realTools();
  for (const name of optionalNames) {
    const tool = tools.get(name);
    assert.equal(tool.promptSnippet, undefined, `${name} promptSnippet`);
    assert.equal(tool.promptGuidelines, undefined, `${name} promptGuidelines`);
    assert(!/load_tools\(/.test(tool.description), `${name} description tells the model to load a tool it can already see`);
  }
});

test('a lazy tool recalled from older context is blocked until its group is loaded', async () => {
  const { handlers, loader } = fixture();
  const blocked = handlers.get('tool_call')({ toolName: 'github_cli' });
  assert.equal(blocked.block, true);
  assert.match(blocked.reason, /load_tools\(\{ groups: \["github"\] \}\)/);
  assert.equal(handlers.get('tool_call')({ toolName: 'bash' }), undefined);
  await loader.execute('inert', { groups: ['github'] });
  assert.equal(handlers.get('tool_call')({ toolName: 'github_cli' }), undefined);
});

test('load receipt is short and repeated loads still return the playbook', async () => {
  const { loader } = fixture();
  const first = resultText(await loader.execute('inert', { groups: ['cron'] }));
  assert.match(first, /^Loaded cron \(jarvis_cron\)\.\n/);
  assert(!/already active/.test(first));
  const again = resultText(await loader.execute('inert', { groups: ['cron'] }));
  assert.match(again, /These tools were already active/);
  assert.match(again, /### cron group/);
  assert(first.length - GROUP_GUIDANCE.cron.lines.join('\n').length < 400, 'receipt boilerplate stays small');
});

test('intentional notify stays in the baseline after startup and reset', async () => {
  const { pi, commands } = fixture();
  assert(pi.getActiveTools().includes('notify'));
  await commands.get('reset-tools').handler('', { ui: { notify: () => {} } });
  assert(pi.getActiveTools().includes('notify'));
});

test('retired baseline tools stay inactive after startup and reset', async () => {
  const { pi, commands } = fixture();
  for (const name of ['intercom', 'find', 'ls']) assert(!pi.getActiveTools().includes(name));
  for (const name of optionalNames) assert(!pi.getActiveTools().includes(name));
  await commands.get('reset-tools').handler('', { ui: { notify: () => {} } });
  for (const name of ['intercom', 'find', 'ls']) assert(!pi.getActiveTools().includes(name));
  assert(pi.getActiveTools().includes('grep'));
  assert(pi.getActiveTools().includes('notify'));
  assert(pi.getActiveTools().includes('codemode'));
});

test('loader advertises exactly the supported groups', () => {
  const { loader } = fixture();
  const advertised = [...loader.description.matchAll(/(?:: |; )([a-z_]+)=/g)].map(match => match[1]);
  assert.deepEqual(advertised, [...groups, 'all']);
});

test('unknown and removed groups are rejected without activating tools', async () => {
  const { pi, loader } = fixture();
  const before = pi.getActiveTools();
  const result = await loader.execute('inert', { groups: ['maps', 'apple_notes', 'cron'] });
  assert.deepEqual(result.details.invalidGroups, ['maps', 'apple_notes']);
  assert.match(resultText(result), /Invalid tool group/);
  assert.deepEqual(pi.getActiveTools(), before, 'a partly invalid request loads nothing');
});

test('all activates supported groups additively and retains their playbooks', async () => {
  const { pi, loader } = fixture();
  const before = pi.getActiveTools();
  const result = await loader.execute('inert', { groups: ['all'] });
  assert.deepEqual(result.details.groups, groups);
  assert.deepEqual(result.details.missingTools, []);
  for (const name of [...before, ...optionalNames]) assert(pi.getActiveTools().includes(name));
  for (const group of groups) assert(result.details.guidance.includes(`### ${group} group`));
});

test('slash-command loading rejects an unknown group and queues the playbook for a valid one', async () => {
  const { pi, commands, messages } = fixture();
  const before = pi.getActiveTools(), notifications = [];
  const ui = { notify: text => notifications.push(text) };
  await commands.get('load-tools').handler('maps', { ui });
  assert.deepEqual(pi.getActiveTools(), before);
  assert.equal(messages.length, 0);
  assert.match(notifications[0], /Invalid group\(s\): maps/);
  await commands.get('load-tools').handler('cron, memory', { ui });
  assert(pi.getActiveTools().includes('jarvis_cron') && pi.getActiveTools().includes('memory'));
  assert.equal(messages.length, 1);
  assert.match(messages[0].content, /### cron group/);
  assert.equal(messages[0].display, false);
});

test('settings template disables only unused built-ins through the real resource loader', async t => {
  const runtime = piRuntimeRoot();
  const sdk = await import(pathToFileURL(join(runtime, 'dist/bundle/index.js')));
  const template = JSON.parse(readFileSync(join(root, '.pi/settings.example.json'), 'utf8'));
  assert.deepEqual(template.extensions, ['-builtin:llama.cpp', '-builtin:mcp']);
  assert.match(template.packages[0].source, /^npm:pi-web-access@\d+\.\d+\.\d+$/, 'template pins an exact version');
  assert.equal(template.packages[0].extensions, undefined);

  const directory = await mkdtemp(join(tmpdir(), 'pi-builtins-test-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const loaded = [];
  const settingsManager = sdk.SettingsManager.inMemory({ extensions: template.extensions });
  const resourceLoader = new sdk.DefaultResourceLoader({ cwd: directory, agentDir: resolve(directory, 'agent'),
    settingsManager, noSkills: true, noPromptTemplates: true, noThemes: true,
    extensionFactories: ['llama.cpp', 'mcp', 'codemode', 'tool-search'].map(name => ({
      name, builtin: true, factory: () => { loaded.push(name); },
    })),
  });
  await resourceLoader.reload();
  assert.deepEqual(resourceLoader.getExtensions().errors, []);
  assert.deepEqual(loaded.sort(), ['codemode', 'tool-search']);
});
