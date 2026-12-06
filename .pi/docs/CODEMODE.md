# Optional codemode

Last checked 2026-12-06 against Pi 1.8.0.

Enabled in `/Users/dylanrapanan/.pi/agent/settings.json` on mac-mini-64:

```json
{
  "defaultTools": ["+codemode"],
  "codemode": { "mode": "on" }
}
```

With mode `on`, codemode adds orchestration without hiding ordinary tools. New
CLI/RPC sessions inherit it unless their tool selection overrides it; existing
sessions need `/reload` or a restart. SDK sessions do not load it: add
`createCodemodeExtension` (Pi `docs/sdk.md`).

## JARVIS integration

- `99-lazy-tools.ts` keeps codemode active at startup and on `/reset-tools` when
  it was already selected. It never forces it on, so project overrides and
  `--exclude-tools` still work.
- `98-slim-provider-payload.ts` shortens only Pi's five built-in tools (`read`,
  `bash`, `edit`, `write`, `grep`) and keeps the `Codemode:` call/return note Pi
  appends to each. Every other tool passes through unchanged. On Claude the hook
  does not fire at all; see the Claude caveat in
  [`SYSTEM_PROMPT_TOKEN_AUDIT.md`](SYSTEM_PROMPT_TOKEN_AUDIT.md).
- Load optional groups **before** starting a script. Pi snapshots callable tools
  at script startup; `load_tools` inside a script does not make the new tools
  available until the next script.
- Prefer scripts for independent reads, aggregation and filtering. Ordinary
  tools remain right for simple operations and individually reviewed side
  effects. The always-on guidance is one rule, in `99-lazy-tools.ts`:
  > Codemode: load groups before scripting; use tools.*, return/text(). After one failed correction, use direct tools; check completed actions before retrying.

  Sandbox details stay in Pi's own tool description.
- Nested calls keep tool-call permission gates and exclusions. This is not a
  rollback mechanism or an extra security boundary: completed actions survive a
  later script failure.

## Verification

### Model-free tests (current)

Nine tests in `.pi/scripts/tests/pi-codemode.test.mjs` run offline against the
installed Pi. `.pi/smoke-test.sh` runs them, and so does the pre-commit hook.
They cover startup and reset, opt-out and exclusion, loading a group then
calling its tool, the callable snapshot, permission rejection with recovery,
excluded nested tools, the script deadline, a stable prompt prefix across a tool
load, and the preserved `Codemode:` note.

### Live model check (2026-10-01, Pi 1.0.0)

Each model had to complete a read-only task: parallel fixture reads, filtering
to an exact expected result, catching a missing-file error and reading again.
Of the models enabled today:

| Model | Result on 2026-10-01 |
| --- | --- |
| omlx-64/Qwen4-35B-A3B-oQ6e-mtp (default) | Not run |
| omlx-64/Qwen3.8-27B-4bit | Pass, including return to oMLX history |
| omlx-64/Qwen3.8-27B-Uncensored-MLX-4bit | Pass |
| omlx/Qwen3.5-9B-4bit | Pass on retry; the first attempt hit a Metal GPU error before any tool call |
| openai-codex/gpt-6-luna | Pass |
| anthropic/claude-opus-5-5, claude-sonnet-5-5, claude-haiku-5-5, claude-fable-5-2 | Not run |

The live check has not been repeated since, so it says nothing about Pi 1.8.0,
the current default model or the Claude models. Three models tested then are no
longer enabled; their rows are in this file's git history. One of them
(Qwen3.6) passed once and then exhausted the 16-call budget on a repeat, which
is why the rule above asks for explicit output and a bounded retry.

Model switches replayed codemode history in both directions (oMLX to Codex and
back).

This is a bounded compatibility check, not a guarantee for arbitrary scripts,
every switching order, third-party tools or future model and server updates. No
production device or account operations were used.

## Re-run

From the JARVIS root:

```bash
node --test .pi/scripts/tests/pi-codemode.test.mjs
node .pi/scripts/pi-codemode-smoke.mjs
# Or selected models, in the history-replay order desired:
node .pi/scripts/pi-codemode-smoke.mjs omlx-64/Qwen4-35B-A3B-oQ6e-mtp openai-codex/gpt-6-luna
```

With no arguments the live script runs every model in `enabledModels` from
`.pi/settings.json`. It uses configured credentials and may incur normal
provider usage. It uses in-memory settings and history, an isolated fixture
directory, only the `read` and `codemode` tools, and a fixture-path guard. It
does not modify saved model or thinking defaults. Results go to the git-ignored
`.pi/runtime/codemode-smoke/<timestamp>/`; the October results are no longer on
disk. `PI_CODEMODE_TEST_TIMEOUT_MS` overrides the 180-second per-model deadline,
and `PI_CODEMODE_TEST_RUNTIME` overrides the installed Pi package.

## Disable / rollback

For one invocation:

```bash
pi --exclude-tools codemode
```

For a project, add `"defaultTools": ["-codemode"]` to its settings. To disable
the global default, remove `+codemode` from the global `defaultTools` list,
keeping the other entries, then start a new session: `/reload` enables tools
newly added to `defaultTools` but does not disable one that was removed.

The settings backup taken in October is no longer on disk. Rollback is removing
the two keys shown at the top.
