import assert from 'node:assert/strict';
import test from 'node:test';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { jiti } from './helpers/pi-import.mjs';

// Offline: host configuration is a temporary file and `ssh` is never started.
const directory = mkdtempSync(join(tmpdir(), 'pi-ssh-test-'));
test.after(() => rmSync(directory, { recursive: true, force: true }));
writeFileSync(join(directory, 'hosts.json'), JSON.stringify([
  { aliases: ['unix-box'], hostName: '192.0.2.10', user: 'pi', defaultCwd: '~', allowedCwdPrefixes: ['~', '/srv/data'], homeDir: '/home/pi', shellType: 'posix' },
  { aliases: ['win-box'], hostName: '192.0.2.20', user: 'dylan', defaultCwd: '~', allowedCwdPrefixes: ['~', 'C:\\Users\\Dylan'], homeDir: 'C:\\Users\\Dylan', shell: 'cmd.exe /c', shellType: 'windows-cmd' },
]));
process.env.JARVIS_SSH_HOSTS_CONFIG = join(directory, 'hosts.json');
delete process.env.JARVIS_SSH_DEFAULT_HOST;

const extensions = resolve(import.meta.dirname, '../extensions');
const { resolveRemoteCwd, normalizeRemotePath } = await jiti.import(join(extensions, 'lib/ssh-remote-path.ts'));
const { tailForModel, stripTerminalOutput } = await jiti.import(join(extensions, 'lib/text.ts'));
const { executeSsh, describeTerminalRead } = await jiti.import(join(extensions, '55-ssh-exec.ts'));

const unix = { homeDir: '/home/pi', defaultCwd: '~', allowedCwdPrefixes: ['~', '/srv/data'], shellType: 'posix' };
const windows = { homeDir: 'C:\\Users\\Dylan', defaultCwd: '~', allowedCwdPrefixes: ['~', 'C:\\Users\\Dylan'], shellType: 'windows-cmd' };
const text = result => result.content.map(part => part.text).join('\n');

test('posix working directories stay inside the allowed prefixes', () => {
  assert.equal(resolveRemoteCwd(unix, undefined), '/home/pi');
  assert.equal(resolveRemoteCwd(unix, '~/projects/'), '/home/pi/projects');
  assert.equal(resolveRemoteCwd(unix, '$HOME/a/../b'), '/home/pi/b');
  assert.equal(resolveRemoteCwd(unix, '/srv/data/x'), '/srv/data/x');
  for (const escape of ['~/..', '~/../other', '/srv/data/../../etc', '/home/pirate', '/etc']) {
    assert.throws(() => resolveRemoteCwd(unix, escape), /outside the allowed SSH workspace/, escape);
  }
  assert.throws(() => resolveRemoteCwd(unix, 'relative/path'), /must be absolute/);
  assert.throws(() => resolveRemoteCwd(unix, '~/a\nb'), /control characters/);
  assert.equal(resolveRemoteCwd({ ...unix, allowedCwdPrefixes: ['/'] }, '/var/log'), '/var/log');
});

test('Windows subdirectories are accepted and traversal out of the prefix is refused', () => {
  assert.equal(resolveRemoteCwd(windows, undefined), 'C:\\Users\\Dylan');
  // Each of these was rejected before, although it is inside the allowed prefix.
  assert.equal(resolveRemoteCwd(windows, 'C:\\Users\\Dylan\\Documents'), 'C:\\Users\\Dylan\\Documents');
  assert.equal(resolveRemoteCwd(windows, 'C:/Users/Dylan/Documents'), 'C:\\Users\\Dylan\\Documents');
  assert.equal(resolveRemoteCwd(windows, 'c:\\users\\dylan\\Documents\\'), 'c:\\users\\dylan\\Documents');
  assert.equal(resolveRemoteCwd(windows, '~/Documents'), 'C:\\Users\\Dylan\\Documents');
  assert.equal(resolveRemoteCwd(windows, '~\\Documents\\..\\Desktop'), 'C:\\Users\\Dylan\\Desktop');
  // Each of these was accepted before, although it leaves the allowed prefix.
  for (const escape of ['~/../../Windows', '~\\..', 'C:\\Users\\Dylan\\..\\Public', 'C:\\Users\\Dylanx', 'C:\\Windows', 'D:\\Users\\Dylan']) {
    assert.throws(() => resolveRemoteCwd(windows, escape), /outside the allowed SSH workspace/, escape);
  }
  assert.throws(() => resolveRemoteCwd(windows, '/Users/Dylan'), /absolute drive path/);
  assert.throws(() => resolveRemoteCwd(windows, 'C:\\Users\\Dylan\\a" & del'), /double quotes/);
  assert.equal(normalizeRemotePath('C:\\', windows), 'C:\\');
});

test('the tool applies the same rules and builds the remote command for each shell', async () => {
  const dry = params => executeSsh({}, { dryRun: true, command: 'ls', ...params });
  assert.match(text(await dry({ host: 'unix-box', cwd: '~/work' })), /cwd: \/home\/pi\/work\n/);
  assert.match(text(await dry({ host: 'win-box', cwd: 'C:\\Users\\Dylan\\Documents' })), /cwd: C:\\Users\\Dylan\\Documents\n/);
  await assert.rejects(dry({ host: 'win-box', cwd: '~/../../Windows' }), /outside the allowed SSH workspace/);
  await assert.rejects(dry({ host: 'unix-box', cwd: '/etc' }), /outside the allowed SSH workspace/);

  const calls = [];
  const pi = { exec: async (command, args) => { calls.push({ command, args }); return { code: 0, stdout: 'ok\n', stderr: '' }; } };
  await executeSsh(pi, { host: 'win-box', command: 'dir', cwd: '~/Documents' });
  await executeSsh(pi, { host: 'unix-box', command: 'ls', cwd: "~/it's" });
  assert.equal(calls[0].command, 'ssh');
  assert.equal(calls[0].args.at(-1), 'cmd.exe /c "cd /d "C:\\Users\\Dylan\\Documents" || exit /b 1 & dir"');
  assert.equal(calls[0].args.at(-2), 'dylan@192.0.2.20');
  // Let a real shell undo the outer quoting: the remote script must come back intact.
  const remote = calls[1].args.at(-1);
  assert(remote.startsWith('bash -lc '));
  const script = execFileSync('bash', ['-c', `printf %s ${remote.slice('bash -lc '.length)}`], { encoding: 'utf8' });
  assert.equal(script, `cd '/home/pi/it'\\''s' || exit $?\nls`);
  assert(calls[1].args.includes('BatchMode=yes'));
});

test('a host must be named; there is no implicit default', async () => {
  await assert.rejects(executeSsh({}, { command: 'ls', dryRun: true }), /SSH host is required\. Allowed aliases: unix-box, win-box/);
  await assert.rejects(executeSsh({}, { host: 'mac-mini-64', command: 'ls', dryRun: true }), /Unsupported SSH host alias/);
});

test('captured output is tail-bounded for the model and kept in full on disk', async () => {
  const lines = Array.from({ length: 5000 }, (_, index) => `line ${index + 1} ${'x'.repeat(40)}`);
  const pi = { exec: async () => ({ code: 0, stdout: lines.join('\n'), stderr: '' }) };
  const result = await executeSsh(pi, { host: 'unix-box', command: 'cat big.log' });
  const shown = text(result);
  assert(Buffer.byteLength(shown) < 52 * 1024, `returned ${Buffer.byteLength(shown)} bytes`);
  assert(shown.includes('line 5000 '), 'the newest output is kept');
  assert(!shown.includes('line 1 '), 'the oldest output is dropped');
  assert.match(shown, /\[ssh host=unix-box .* exit=0\]/, 'the status line survives truncation');
  assert.match(shown, /\[ssh output truncated: showing the last \d+ of 5002 lines/);
  assert.equal(result.details.truncated, true);
  const saved = result.details.fullOutputPath;
  try {
    assert.equal(statSync(saved).mode & 0o777, 0o600);
    assert(readFileSync(saved, 'utf8').startsWith('line 1 '));
  } finally { rmSync(dirname(saved), { recursive: true, force: true }); }

  const small = await executeSsh({ exec: async () => ({ code: 3, stdout: 'out', stderr: 'err' }) }, { host: 'unix-box', command: 'false' });
  assert.equal(small.details.truncated, false);
  assert.equal(small.details.fullOutputPath, undefined);
  assert.equal(small.details.ok, false);
  assert.match(text(small), /^out\n\n--- stderr ---\nerr\n\n\[ssh host=unix-box .* exit=3\]$/);
});

test('reading a session returns scrolled output for streams and the screen for full-screen programs', () => {
  const screen = 'row 39\nrow 40';
  const base = { cols: 120, rows: 40, dropped: false };
  // A build that printed 500 lines: before, only the visible rows came back.
  const transcript = Array.from({ length: 500 }, (_, index) => `build step ${index + 1}`).join('\n');
  const stream = describeTerminalRead({ ...base, alternateScreen: false, screen, transcript });
  assert(stream.startsWith('build step 1\n') && stream.endsWith('build step 500'));
  assert(!stream.includes('terminal screen'));
  // vim/top repaint the alternate buffer; their escape-code transcript is noise.
  assert.equal(describeTerminalRead({ ...base, alternateScreen: true, screen, transcript }), `--- terminal screen (120x40) ---\n${screen}`);
  assert.equal(describeTerminalRead({ ...base, alternateScreen: false, screen, transcript: '' }), `(no new output)\n\n--- terminal screen (120x40) ---\n${screen}`);
  assert.equal(describeTerminalRead({ ...base, alternateScreen: false, screen: '', transcript: '' }), '(no new output)');
  assert.match(describeTerminalRead({ ...base, alternateScreen: false, screen, transcript: 'tail', dropped: true }), /^\[earlier output dropped; showing the most recent 4 B\]\ntail$/);
});

test('terminal text is cleaned without gluing progress updates together', () => {
  assert.equal(stripTerminalOutput('\u001b[32mok\u001b[0m\r\n\u001b]0;title\u0007next\r\n'), 'ok\nnext');
  assert.equal(stripTerminalOutput('10%\r50%\r100%\r\ndone'), '100%\ndone');
  assert.equal(stripTerminalOutput('a\u0000b\u0007c'), 'abc');
  const tail = tailForModel('é'.repeat(40_000));
  assert.equal(tail.truncated, true);
  assert(Buffer.byteLength(tail.text) <= 50 * 1024);
  assert(!tail.text.includes('\uFFFD'), 'never cuts inside a multi-byte character');
  assert.deepEqual(tailForModel('a\nb'), { text: 'a\nb', truncated: false, totalLines: 2, totalBytes: 3, keptLines: 2, keptBytes: 3 });
});
