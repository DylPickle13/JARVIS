import assert from 'node:assert/strict';
import test from 'node:test';
import { resolve } from 'node:path';
import { jiti } from './helpers/pi-import.mjs';

const { dangerousReason, registerGithubCli } = await jiti.import(resolve(import.meta.dirname, '../extensions/56-github-cli.ts'));

// `gh` is never started: the executor is a recorder.
function fixture() {
  const calls = [], tools = new Map();
  const exec = async (command, args, options) => { calls.push({ command, args, options }); return { code: 0, stdout: 'done', stderr: '', killed: false }; };
  registerGithubCli({ registerTool: tool => tools.set(tool.name, tool) }, exec);
  const run = params => tools.get('github_cli').execute('id', params, undefined, undefined, { cwd: process.cwd() });
  return { calls, run, tool: tools.get('github_cli') };
}

test('reads and routine writes run without confirmation', () => {
  for (const args of [
    ['repo', 'view', 'o/r', '--json', 'name'],
    ['repo', 'list', 'o', '--limit', '100'],
    ['repo', 'clone', 'o/r'],
    ['repo', 'create', 'o/new', '--private'],
    ['pr', 'list', '--search', 'merge'],
    ['pr', 'view', '12', '--json', 'title'],
    ['pr', 'create', '--title', 'delete old code', '--body', 'x'],
    ['pr', 'comment', '12', '--body', 'please merge'],
    ['pr', 'close', '12'],
    ['issue', 'list', '-l', 'delete'],
    ['issue', 'close', '3'],
    ['label', 'create', 'delete'],
    ['release', 'download', 'v1', '-R', 'o/r'],
    ['release', 'create', 'v2'],
    ['run', 'list', '--workflow', 'ci.yml'],
    ['workflow', 'run', 'ci.yml'],
    ['search', 'repos', 'delete'],
    ['search', 'code', 'merge transfer archive'],
    ['secret', 'list'],
    ['alias', 'list'],
    ['extension', 'list'],
    ['auth', 'status'],
    ['api', '/user/repos', '--paginate'],
    ['api', 'repos/o/r/commits', '--jq', '.[0].sha'],
    ['api', '-X', 'GET', 'search/issues', '-f', 'q=repo:o/r is:open'],
    ['api', '--method=GET', 'search/code', '--raw-field', 'q=delete'],
    ['api', 'graphql', '-f', 'query={viewer{login}}'],
    ['api', 'graphql', '--paginate', '-f', 'query=query($o:String!){organization(login:$o){id}}', '-F', 'o=acme'],
  ]) assert.equal(dangerousReason(args), undefined, JSON.stringify(args));
});

test('API writes need confirmation however the method is spelled', () => {
  for (const args of [
    ['api', '-X', 'DELETE', '/repos/o/r'],
    ['api', '-XDELETE', '/repos/o/r'], // attached value: slipped through before
    ['api', '-XPOST', '/repos/o/r/dispatches'],
    ['api', '-X=PATCH', '/repos/o/r'],
    ['api', '-iXDELETE', '/repos/o/r'], // clustered with the boolean -i
    ['api', '--method', 'put', '/repos/o/r/topics'],
    ['api', '--method=DELETE', '/repos/o/r'],
    ['api', '/repos/o/r/issues', '-f', 'title=x'], // fields default the method to POST
    ['api', '/repos/o/r/issues', '-ftitle=x'],
    ['api', '/repos/o/r/issues', '--field=title=x'],
    ['api', '/repos/o/r/issues', '--input', 'body.json'],
    ['api', '-X', 'GET', '/repos/o/r', '--input', '-'],
    ['api', '-X', 'DELETE', '/repos/o/r', '--header', '-XGET'], // a later "method" inside a header value must not hide the real one
    ['api', '-X', 'GET', '-X', 'DELETE', '/repos/o/r'],
    ['api', 'graphql', '-f', 'query=mutation{deleteRepository(input:{}){clientMutationId}}'],
    ['api', 'graphql', '-F', 'query=@query.graphql'], // cannot be inspected
    ['api', 'graphql', '-F', 'owner=acme'], // no readable document at all
    ['-R', 'o/r', 'api', '-XDELETE', '/repos/o/r'],
  ]) assert.match(String(dangerousReason(args)), /API request|GraphQL request/, JSON.stringify(args));
});

test('destructive, irreversible and access-granting commands need confirmation', () => {
  for (const args of [
    ['repo', 'delete', 'o/r'], ['repo', 'archive', 'o/r'], ['repo', 'rename', 'new'], ['repo', 'edit', '--visibility', 'public'],
    ['repo', 'sync', '--force'], ['repo', 'deploy-key', 'delete', '1'], ['repo', 'deploy-key', 'add', 'key.pub'], ['repo', 'autolink', 'delete', '1'],
    ['issue', 'delete', '12'], ['issue', 'transfer', '12', 'o/other'],
    ['pr', 'merge', '12', '--admin'], ['pr', 'close', '12', '--delete-branch'], ['pr', 'close', '12', '-d'],
    ['label', 'delete', 'bug'], ['run', 'delete', '1'], ['run', 'cancel', '1'], ['cache', 'delete', '--all'], ['workflow', 'disable', 'ci.yml'],
    ['release', 'delete', 'v1'], ['release', 'delete-asset', 'v1', 'a.zip'], ['gist', 'delete', 'abc'], ['codespace', 'delete'],
    ['project', 'delete', '1'], ['project', 'item-delete', '1'],
    ['secret', 'set', 'TOKEN'], ['secret', 'delete', 'TOKEN'], ['variable', 'set', 'X'], ['variable', 'delete', 'X'],
    ['ssh-key', 'add', 'id.pub'], ['ssh-key', 'delete', '1'], ['gpg-key', 'add', 'k'],
    ['extension', 'install', 'someone/gh-thing'], ['extension', 'exec', 'thing'], ['alias', 'set', 'x', '!sh -c id'], ['config', 'set', 'editor', 'x'],
    // Flags placed before the verb must not hide it, whether or not they take a value.
    ['-R', 'o/r', 'pr', 'merge', '12'], ['pr', '--repo', 'o/r', 'merge', '12'], ['pr', '--web', 'merge', '12'], ['issue', '--body', 'x', 'delete', '3'],
  ]) {
    const reason = dangerousReason(args);
    assert(reason && !reason.startsWith('Blocked permanently'), `${JSON.stringify(args)} => ${reason}`);
  }
});

test('token-printing and auth commands stay blocked even with allowDangerous', async () => {
  const { calls, run } = fixture();
  for (const args of [['auth', 'token'], ['auth', 'status', '--show-token'], ['auth', 'login'], ['auth', 'logout'], ['--hostname', 'x', 'auth', 'token'], ['auth', '--foo=1', 'token']]) {
    assert.match(String(dangerousReason(args)), /^Blocked permanently/, JSON.stringify(args));
    await assert.rejects(run({ args, allowDangerous: true }), /Blocked permanently/);
  }
  assert.equal(calls.length, 0);
});

test('confirmation gates execution; the token reaches gh only through its own environment', async () => {
  const previous = process.env.GH_TOKEN;
  process.env.GH_TOKEN = 'ghp_fixturefixturefixturefixture0123';
  try {
    const { calls, run } = fixture();
    await assert.rejects(run({ args: ['api', '-XDELETE', '/repos/o/r'] }), /Mutating GitHub API request: DELETE\. Re-run only after explicit user confirmation/);
    await assert.rejects(run({ args: ['pr', 'merge', '1'] }), /gh pr merge/);
    assert.equal(calls.length, 0, 'nothing ran without confirmation');

    const confirmed = await run({ args: ['pr', 'merge', '1'], allowDangerous: true, stdin: 'body' });
    assert.equal(confirmed.details.dangerous, true);
    const read = await run({ args: ['pr', 'list'] });
    assert.equal(read.details.dangerous, false);
    assert.equal(read.content[0].text, 'done');
    assert.deepEqual(calls.map(call => call.args), [['pr', 'merge', '1'], ['pr', 'list']]);
    assert.equal(calls[0].options.env.GH_TOKEN, process.env.GH_TOKEN);
    assert.equal(calls[0].options.env.GH_PROMPT_DISABLED, '1');
    assert.equal(calls[0].options.stdin, 'body');
    assert(!JSON.stringify(confirmed).includes(process.env.GH_TOKEN), 'the token never appears in a result');

    await assert.rejects(run({ args: ['api', '/user', '-H', `Authorization: token ${process.env.GH_TOKEN}`] }), /Do not pass GitHub tokens/);
    await assert.rejects(run({ args: ['gh', 'pr', 'list'] }), /omit `gh` itself/);
    assert.equal(calls.length, 2);
  } finally {
    if (previous === undefined) delete process.env.GH_TOKEN; else process.env.GH_TOKEN = previous;
  }
});

test('output containing a token is redacted before it reaches the model', async () => {
  const previous = process.env.GH_TOKEN;
  process.env.GH_TOKEN = 'ghp_fixturefixturefixturefixture0123';
  try {
    const tools = new Map();
    registerGithubCli({ registerTool: tool => tools.set(tool.name, tool) },
      async () => ({ code: 0, stdout: `token=${process.env.GH_TOKEN} other=github_pat_ABCDEFG123`, stderr: '', killed: false }));
    const result = await tools.get('github_cli').execute('id', { args: ['api', '/user'] }, undefined, undefined, { cwd: process.cwd() });
    assert.equal(result.content[0].text, 'token=[REDACTED_GITHUB_TOKEN] other=[REDACTED_GITHUB_TOKEN]');
  } finally {
    if (previous === undefined) delete process.env.GH_TOKEN; else process.env.GH_TOKEN = previous;
  }
});
