import assert from 'node:assert/strict';
import test from 'node:test';
import { execFileSync, spawnSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { jiti } from './helpers/pi-import.mjs';

const lib = resolve(dirname(fileURLToPath(import.meta.url)), '../extensions/lib/shell-quote.ts');
const { shellQuote, shellQuoteIfNeeded } = await jiti.import(lib);

// Real shells judge the quoting. macOS remotes log in with zsh, Linux ones with bash; sh is the floor.
const shells = ['sh', 'bash', 'zsh'].filter(shell => spawnSync(shell, ['-c', 'exit 0']).status === 0);

const HOSTILE = [
  '', 'plain', "it's", "'", "'''", "''", 'a b\tc', ' leading and trailing ',
  '$(echo injected) `echo injected` $HOME ${PATH}', '"; echo injected #', 'a && b | c > /dev/null; d',
  'line one\nline two\n', '\\', "\\'", 'C:\\Users\\Dylan', '-n', '--', '*?[a]~', '!history', '#comment',
  'naïve 日本語 🎛️',
];

test('at least one POSIX shell is available to judge the quoting', () => {
  assert(shells.includes('sh'), `found: ${shells.join(', ') || 'none'}`);
});

for (const shell of shells) {
  test(`${shell} reads every quoted value back unchanged, as exactly one word`, () => {
    for (const value of HOSTILE) {
      for (const quote of [shellQuote, shellQuoteIfNeeded]) {
        const quoted = quote(value);
        const script = `set -- ${quoted}; printf '%s:%s' "$#" "$1"`;
        assert.equal(execFileSync(shell, ['-c', script], { encoding: 'utf8' }), `1:${value}`, `${quote.name}(${JSON.stringify(value)}) = ${quoted}`);
      }
    }
  });
}

test('shellQuote always quotes, so a value can never be read as an option or an operator', () => {
  for (const value of HOSTILE) {
    const quoted = shellQuote(value);
    assert(quoted.startsWith("'") && quoted.endsWith("'"), quoted);
  }
  assert.equal(shellQuote('plain'), "'plain'");
  assert.equal(shellQuote("it's"), "'it'\\''s'");
});

test('shellQuoteIfNeeded leaves plain words bare and quotes the rest', () => {
  for (const word of ['drive', 'files.list', '--params', 'user@example.com', 'a/b:c,d+e=f%20', '-']) {
    assert.equal(shellQuoteIfNeeded(word), word);
  }
  for (const value of ['', 'a b', '~', '*', '{"q":"x"}', "it's", '$HOME', 'a;b', 'a\nb']) {
    assert.equal(shellQuoteIfNeeded(value), shellQuote(value), JSON.stringify(value));
  }
});
