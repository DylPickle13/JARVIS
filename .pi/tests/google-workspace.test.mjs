import assert from 'node:assert/strict';
import test from 'node:test';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { jiti } from './helpers/pi-import.mjs';

const { registerGoogleWorkspace, prepareGoogleArguments, buildWorkspaceArgs } = await jiti.import(resolve(import.meta.dirname, '../extensions/30-google-access.ts'));

const FOLDER = 'application/vnd.google-apps.folder';
const text = result => result.content.map(part => part.text).join('\n');

// A pretend Drive behind a pretend gws. No Google request and no real gws, git or trash.
function fixture(t, { failOn, tracked = false, trashWorks = true } = {}) {
  const cwd = mkdtempSync(join(tmpdir(), 'pi-google-test-'));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const drive = {
    root: { id: 'root', name: 'Mixes', mimeType: FOLDER },
    children: {
      root: [{ id: 'f1', name: 'a.txt', mimeType: 'text/plain' }, { id: 'd1', name: 'sub', mimeType: FOLDER }],
      d1: [{ id: 'f2', name: 'b.txt', mimeType: 'text/plain' }],
    },
  };
  const calls = [];
  const exec = async (command, args, options = {}) => {
    calls.push({ command, args, options });
    const ok = stdout => ({ code: 0, stdout, stderr: '', killed: false });
    if (command === 'git') return ok(tracked ? 'keep/tracked.txt\0' : '');
    if (command === 'trash') {
      if (!trashWorks) return { code: 1, stdout: '', stderr: 'no trash', killed: false };
      renameSync(args[0], join(cwd, '.trashed'));
      return ok('');
    }
    const at = args.indexOf('--params');
    const params = at >= 0 ? JSON.parse(args[at + 1]) : {};
    if (args[2] === 'list') {
      const parent = /'([^']+)' in parents/.exec(params.q)?.[1];
      return ok(JSON.stringify({ files: drive.children[parent] ?? [] }));
    }
    if (params.alt !== 'media') return ok(JSON.stringify(drive.root));
    if (params.fileId === failOn) return { code: 1, stdout: '', stderr: 'network down', killed: false };
    writeFileSync(resolve(options.cwd, args[args.indexOf('--output') + 1]), `content of ${params.fileId}`);
    return ok('');
  };
  const tools = new Map();
  registerGoogleWorkspace({ registerTool: tool => tools.set(tool.name, tool), registerCommand() {} }, exec);
  const tool = tools.get('google_workspace');
  const run = params => tool.execute('id', tool.prepareArguments(params), undefined, undefined, { cwd });
  return { cwd, calls, run, tool };
}

test('the schema is strict and free of duplicate spellings', t => {
  const { tool } = fixture(t);
  const names = Object.keys(tool.parameters.properties);
  assert.equal(tool.parameters.additionalProperties, false);
  assert.deepEqual(tool.parameters.required, ['action']);
  assert(names.length <= 32, `${names.length} parameters`);
  for (const alias of ['product', 'json', 'start', 'end', 'dest', 'fileId', 'id', 'name', 'command', 'service', 'resource', 'resources', 'method', 'rawFlags']) {
    assert(!names.includes(alias), alias);
  }
  assert.equal(tool.promptGuidelines, undefined);
});

test('calls written with the old spellings are folded into the current ones', () => {
  assert.deepEqual(prepareGoogleArguments({ product: 'workspace', action: 'call', service: 'drive', resource: 'files', method: 'list', json: { a: 1 } }),
    { action: 'call', path: ['drive', 'files', 'list'], body: { a: 1 } });
  assert.deepEqual(prepareGoogleArguments({ action: 'calendar_events', start: '2026-01-01', end: '2026-01-02' }),
    { action: 'calendar_events', timeMin: '2026-01-01', timeMax: '2026-01-02' });
  assert.deepEqual(prepareGoogleArguments({ action: 'raw', command: "gws drive files list --params '{\"pageSize\":2}'" }),
    { action: 'raw', args: ['drive', 'files', 'list', '--params', '{"pageSize":2}'] });
  assert.deepEqual(prepareGoogleArguments({ action: 'drive_download_folder', id: 'abc', dest: 'out', name: 'ignored-when-folderName-set', folderName: 'Mixes' }),
    { action: 'drive_download_folder', folderId: 'abc', destination: 'out', folderName: 'Mixes' });
  assert.equal(prepareGoogleArguments({ action: 'status' }).action, 'help');
  assert.equal(prepareGoogleArguments({ path: 'drive.files.list' }).action, 'call');
  // The current spelling wins over a legacy one given alongside it.
  assert.deepEqual(prepareGoogleArguments({ action: 'call', path: ['a', 'b'], body: 1, json: 2 }), { action: 'call', path: ['a', 'b'], body: 1 });
  const broken = { action: 'raw', command: "unterminated 'quote" };
  assert.equal(prepareGoogleArguments(broken), broken, 'left for validation to report');
});

test('arguments for gws are built without a shell and credential export is refused', () => {
  assert.deepEqual(buildWorkspaceArgs({ action: 'call', path: ['gmail', 'users', 'messages', 'list'], params: { userId: 'me' }, fields: 'messages(id)', body: { x: 1 }, pageAll: true, format: 'json' }, '/tmp'),
    ['gmail', 'users', 'messages', 'list', '--params', '{"fields":"messages(id)","userId":"me"}', '--json', '{"x":1}', '--format', 'json', '--page-all']);
  assert.deepEqual(buildWorkspaceArgs({ action: 'help', path: ['drive', 'files'] }, '/tmp'), ['drive', 'files', '--help']);
  assert.deepEqual(buildWorkspaceArgs({ action: 'schema', target: 'drive.files.list', resolveRefs: true }, '/tmp'), ['schema', 'drive.files.list', '--resolve-refs']);
  assert.deepEqual(buildWorkspaceArgs({ action: 'auth', authAction: 'status' }, '/tmp'), ['auth', 'status']);
  assert.throws(() => buildWorkspaceArgs({ action: 'call', path: ['drive'] }, '/tmp'), /call requires path/);
  for (const params of [{ action: 'auth', authAction: 'export' }, { action: 'raw', args: ['auth', 'export', '--unmasked'] }, { action: 'raw', args: ['--format', 'json', 'auth', 'export'] }]) {
    assert.throws(() => buildWorkspaceArgs(params, '/tmp'), /prints decrypted credentials and is blocked/);
  }
});

test('calendar listings get sensible defaults and reject an unknown window', () => {
  const params = args => JSON.parse(args[args.indexOf('--params') + 1]);
  const upcoming = params(buildWorkspaceArgs({ action: 'calendar_events', when: 'upcoming', maxResults: 5 }, '/tmp'));
  assert.equal(upcoming.calendarId, 'primary');
  assert.equal(upcoming.maxResults, 5);
  assert.equal(upcoming.singleEvents, true);
  assert.equal(upcoming.orderBy, 'startTime');
  assert(!Number.isNaN(Date.parse(upcoming.timeMin)) && upcoming.timeMax === undefined);
  const day = params(buildWorkspaceArgs({ action: 'calendar_events', timeMin: '2026-03-01', timeMax: '2026-03-01' }, '/tmp'));
  assert.equal(new Date(day.timeMax) - new Date(day.timeMin), 24 * 3600 * 1000 - 1);
  // Before, an unrecognised window was ignored and "upcoming" was returned instead.
  assert.throws(() => buildWorkspaceArgs({ action: 'calendar_events', when: 'yesterday' }, '/tmp'), /Unknown calendar window "yesterday"/);
});

test('gws gets .env overrides in its own environment; Pi and its other children do not', async t => {
  const { cwd, calls, run } = fixture(t);
  writeFileSync(join(cwd, '.env'), 'GOOGLE_API_KEY=dotenv-only-secret\nGOOGLE_WORKSPACE_CLI_CONFIG_DIR=/tmp/gws-config\n');
  const saved = { key: process.env.GOOGLE_API_KEY, dir: process.env.GOOGLE_WORKSPACE_CLI_CONFIG_DIR };
  delete process.env.GOOGLE_API_KEY;
  delete process.env.GOOGLE_WORKSPACE_CLI_CONFIG_DIR;
  try {
    const before = JSON.stringify(process.env);
    const result = await run({ action: 'call', path: ['drive', 'files', 'list'] });
    assert.equal(result.details.ok, true);
    assert.equal(JSON.stringify(process.env), before, 'the process environment is not modified');
    const { options } = calls.at(-1);
    assert.equal(options.env.GOOGLE_WORKSPACE_CLI_CONFIG_DIR, '/tmp/gws-config');
    assert.equal(options.env.GOOGLE_API_KEY, undefined, 'unrelated Google keys in .env are not handed to gws');
  } finally {
    if (saved.key !== undefined) process.env.GOOGLE_API_KEY = saved.key;
    if (saved.dir !== undefined) process.env.GOOGLE_WORKSPACE_CLI_CONFIG_DIR = saved.dir;
  }
});

test('a failed gws call is reported as an error result with secrets redacted', async t => {
  const tools = new Map();
  registerGoogleWorkspace({ registerTool: tool => tools.set(tool.name, tool), registerCommand() {} },
    async () => ({ code: 2, stdout: '', stderr: '{"error":"denied","access_token":"ya29.secret"}', killed: false }));
  const result = await tools.get('google_workspace').execute('id', { action: 'call', path: ['drive', 'files', 'list'] }, undefined, undefined, { cwd: tmpdir() });
  assert.equal(result.isError, true);
  assert.match(text(result), /failed \(exit 2\)/);
  assert(!text(result).includes('ya29.secret') && text(result).includes('<redacted>'));
});

test('a Drive folder downloads recursively into a new directory', async t => {
  const { cwd, run } = fixture(t);
  const result = await run({ action: 'drive_download_folder', folderId: 'root', destination: 'mixes', manifest: true });
  assert.equal(result.details.ok, true, text(result));
  assert.equal(readFileSync(join(cwd, 'mixes/a.txt'), 'utf8'), 'content of f1');
  assert.equal(readFileSync(join(cwd, 'mixes/sub/b.txt'), 'utf8'), 'content of f2');
  const manifest = JSON.parse(readFileSync(join(cwd, 'mixes/.drive-download-manifest.json'), 'utf8'));
  assert.deepEqual(manifest.items.filter(item => item.localPath).map(item => item.localPath).sort(), ['mixes/a.txt', 'mixes/sub/b.txt']);
  await assert.doesNotReject(run({ action: 'drive_download_folder', folderId: 'root', destination: '../outside' }).then(outside => {
    assert.equal(outside.isError, true);
    assert.match(text(outside), /must be inside the current working directory/);
  }));
});

test('overwrite never destroys the existing copy when the download fails', async t => {
  const { cwd, run } = fixture(t, { failOn: 'f2' });
  mkdirSync(join(cwd, 'mixes'));
  writeFileSync(join(cwd, 'mixes/precious.wav'), 'irreplaceable');
  const refused = await run({ action: 'drive_download_folder', folderId: 'root', destination: 'mixes' });
  assert.match(text(refused), /exists and is not empty/);

  const failed = await run({ action: 'drive_download_folder', folderId: 'root', destination: 'mixes', overwrite: true });
  assert.equal(failed.isError, true);
  assert.match(text(failed), /network down/);
  // Before, the directory was deleted first and the download failed afterwards.
  assert.equal(readFileSync(join(cwd, 'mixes/precious.wav'), 'utf8'), 'irreplaceable');
  assert.deepEqual(readdirSync(cwd).sort(), ['mixes'], 'no partial directory is left behind');
});

test('a successful overwrite swaps in the new copy and moves the old one to the Trash', async t => {
  const { cwd, calls, run } = fixture(t);
  mkdirSync(join(cwd, 'mixes'));
  writeFileSync(join(cwd, 'mixes/old.wav'), 'previous');
  const dry = await run({ action: 'drive_download_folder', folderId: 'root', destination: 'mixes', overwrite: true, dryRun: true });
  assert.match(text(dry), /Dry run: would download 2 files and create 1 folders.*moved to the Trash/s);
  assert.deepEqual(readdirSync(join(cwd, 'mixes')), ['old.wav'], 'a dry run changes nothing');

  const result = await run({ action: 'drive_download_folder', folderId: 'root', destination: 'mixes', overwrite: true });
  assert.equal(result.details.ok, true, text(result));
  assert.match(text(result), /previous copy was moved to the Trash/);
  assert.deepEqual(readdirSync(join(cwd, 'mixes')).sort(), ['a.txt', 'sub']);
  assert.equal(readFileSync(join(cwd, '.trashed/old.wav'), 'utf8'), 'previous', 'the old copy still exists');
  assert.deepEqual(calls.find(call => call.command === 'trash').args, [join(cwd, 'mixes')]);
  assert(!readdirSync(cwd).some(name => name.includes('.partial-')));
});

test('without a working trash the old copy is set aside, never deleted', async t => {
  const { cwd, run } = fixture(t, { trashWorks: false });
  mkdirSync(join(cwd, 'mixes'));
  writeFileSync(join(cwd, 'mixes/old.wav'), 'previous');
  const result = await run({ action: 'drive_download_folder', folderId: 'root', destination: 'mixes', overwrite: true });
  assert.equal(result.details.ok, true, text(result));
  const aside = readdirSync(cwd).find(name => name.startsWith('mixes.replaced-'));
  assert(aside, 'previous copy kept beside the new one');
  assert.equal(readFileSync(join(cwd, aside, 'old.wav'), 'utf8'), 'previous');
  assert(existsSync(join(cwd, 'mixes/a.txt')));
});

test('overwrite refuses directories under version control', async t => {
  const { cwd, calls, run } = fixture(t, { tracked: true });
  mkdirSync(join(cwd, 'keep'));
  writeFileSync(join(cwd, 'keep/tracked.txt'), 'source code');
  const result = await run({ action: 'drive_download_folder', folderId: 'root', destination: 'keep', overwrite: true });
  assert.equal(result.isError, true);
  assert.match(text(result), /Refusing to replace keep: it contains version-controlled files/);
  assert.equal(readFileSync(join(cwd, 'keep/tracked.txt'), 'utf8'), 'source code');
  assert(!calls.some(call => call.command === 'trash'));

  mkdirSync(join(cwd, 'repo/.git'), { recursive: true });
  const repo = await run({ action: 'drive_download_folder', folderId: 'root', destination: 'repo', overwrite: true });
  assert.match(text(repo), /Refusing to replace a git repository/);
});
