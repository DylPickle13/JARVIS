# System Prompt Token Audit Workflow

Updated: 2026-10-04 EDT

For the Pi 1.0 forced-prompt cache invalidator, its fix and offline prefix tests,
see [Prompt-cache compatibility](PROMPT_CACHE.md). Persisted transcripts alone do
not show request-time forced-prompt projection; audit the full `session.prompt()`
lifecycle before attributing a miss to provider routing.

Use this guide to see how much of a Pi request comes from instructions, tool schemas, and conversation text. Run payload captures only in an isolated development checkout: the temporary extension deliberately stops Pi before sending the request.

## Latest Claude audit (exact provider tokens)

Measured with Anthropic `count_tokens` on captured first-turn requests
(`anthropic/claude-opus-5-5`, OAuth, message `hi`):

| Step | Total | System | Tools |
|---|---:|---:|---:|
| Baseline | 10,945 | 2,779 | 8,156 (16 tools) |
| Uninstalled `pi-intercom`; `find`/`ls` off | 8,229 | 2,405 | 5,814 (13) |
| `maps` lazy group; terse `ssh` schema | 7,602 | 2,176 | 5,416 (12) |

Tool counts include ~286 tokens of fixed Anthropic tool-use overhead.

**Claude caveat:** `pi-anthropic-oauth-ios3` never calls `onPayload`, so
`before_provider_request` does not fire. On Claude, `98-slim-provider-payload.ts`
only compacts prompt sections (`before_agent_start`); its tool-description
overrides and schema stripping do not apply. We intentionally do not patch
the OAuth package. Since 2026-12-06 the slimmer only touches Pi's five built-in
coding tools; JARVIS-owned tools are written tersely at their source and are the
same on every provider. Method B's
hook capture likewise fails on Claude — capture with a temporary extension
that wraps `globalThis.fetch`, writes the `anthropic.com/.../messages` body,
and exits 42. A copied checkout must be run with `pi -p --approve` (project
trust) and needs `projects/operation-jarvis/voice/APPEND_SYSTEM.md`.

## Earlier offline wording audit

The 2026-10-04 shortening pass preserved the local facts, owner-directed Intercom
policy, browser/SSH/privacy safeguards, and editing rules. It changed the local
context/template and added exact known-line compactions; tool schemas, on-demand
playbooks, model settings, services, and Intercom behavior were not changed.

| Instruction text | Before (chars) | After (chars) | Reduction |
|---|---:|---:|---:|
| Project `.pi/APPEND_SYSTEM.md` | 2,992 | 2,301 | 23.1% |
| Generated rules section | 3,734 | 3,378 | 9.5% |
| Reconstructed system instructions | 8,705 | 7,658 | 12.0% |

These are offline character counts, **not provider tokens or full-request sizes**.
The reconstruction used only the current session's structured instruction
snapshot, replaced its addendum with the current on-disk context, and applied the
startup/request slimming hooks. It excludes schemas and conversation; no Pi run,
provider request, live session reload, or payload-capture extension was used.
All 31 targeted slimming/lazy-tool/codemode tests passed, including unknown-rule,
safety-policy, schema, and cache-prefix preservation checks. Existing sessions
need an owner-controlled `/reload` while idle to activate the changes.

## What is being measured

A Pi provider request usually contains:

- `instructions`: system/developer/project prompt text after extensions modify it.
- `tools`: provider-visible tool schemas.
- `input` / messages: the user prompt and conversation context.

Provider usage reports count tokens for the whole request, including the user message and conversation. For a fresh first turn with a short message, that gives a useful estimate of prompt and tool overhead. Check cache-read and cache-write counts as well as `usage.input`.

To break the request down, capture the payload before sending it and measure the characters in `instructions`, `tools`, and individual schemas. `chars / 4` is a rough token estimate, not an exact count.

## Method A: exact first-turn usage from session logs

Use this after a real first turn has completed. The example selects the most recently modified session for the current working directory; confirm it is the session you intended to measure.

```bash
python3 - <<'PY'
import json
from pathlib import Path

session_root = Path.home() / ".pi/agent/sessions"
current_cwd = str(Path.cwd())

candidates = []
for path in session_root.glob("*/*.jsonl"):
    try:
        header = json.loads(path.open().readline())
    except Exception:
        continue
    if header.get("cwd") == current_cwd:
        candidates.append(path)

session = max(candidates, key=lambda p: p.stat().st_mtime)
print("session", session)

for line_no, line in enumerate(session.open(), 1):
    event = json.loads(line)
    if event.get("type") != "message":
        continue
    msg = event.get("message") or {}
    if msg.get("role") == "assistant" and msg.get("usage"):
        usage = msg["usage"]
        effective_input = (usage.get("input") or 0) + (usage.get("cacheRead") or 0) + (usage.get("cacheWrite") or 0)
        print("line", line_no)
        print(json.dumps(usage, indent=2))
        print("effectiveInput", effective_input)
        break
PY
```

Notes:

- `usage.input` is uncached input for that request.
- `effectiveInput = input + cacheRead + cacheWrite` is useful when prompt caching is active.
- This is exact provider-reported usage, but it includes the user message and any prior conversation context.

## Method B: capture provider payload for component breakdown

Use this to find which parts of the request take the most space.

In the isolated checkout, create a temporary extension **inside `.pi/extensions` with a name that sorts last**. It must run after filters such as `98-slim-provider-payload.ts` and `99-lazy-tools.ts`.

> The extension exits Pi before sending the request. Remove it immediately afterward or subsequent requests will also abort. Do not load it into live conversations.

```bash
cat > .pi/extensions/zzzz-capture-provider-payload.ts <<'TS'
import { writeFileSync } from 'node:fs';
import type { ExtensionAPI } from '@earendil-works/pi-coding-agent';

export default function captureProviderPayload(pi: ExtensionAPI) {
  pi.on('before_agent_start', (event) => {
    const opts: any = (event as any).systemPromptOptions;
    writeFileSync('/tmp/pi-system-prompt-meta.json', JSON.stringify({
      systemPromptChars: event.systemPrompt.length,
      selectedTools: opts?.selectedTools,
      selectedToolsCount: opts?.selectedTools?.length,
      promptGuidelinesCount: opts?.promptGuidelines?.length ?? null,
      toolSnippetsCount: opts?.toolSnippets ? Object.keys(opts.toolSnippets).length : null,
      skills: opts?.skills?.map((s: any) => s.name) ?? [],
    }, null, 2));
  });

  pi.on('before_provider_request', (event) => {
    writeFileSync('/tmp/pi-provider-payload.json', JSON.stringify((event as any).payload));
    process.exit(42);
  });
}
TS

rm -f /tmp/pi-system-prompt-meta.json /tmp/pi-provider-payload.json
(pi -p --no-session "system prompt audit probe" \
  >/tmp/pi-prompt-capture.out 2>/tmp/pi-prompt-capture.err; echo exit:$?)

rm -f .pi/extensions/zzzz-capture-provider-payload.ts
```

Expected exit code is `42`.

If the extension is not removed, remove it manually:

```bash
rm -f .pi/extensions/zzzz-capture-provider-payload.ts
```

## Analyze the captured payload

```bash
python3 - <<'PY'
import json
from pathlib import Path

payload_path = Path('/tmp/pi-provider-payload.json')
meta_path = Path('/tmp/pi-system-prompt-meta.json')

payload = json.loads(payload_path.read_text())
meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}

def compact_json_chars(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(',', ':')))

def tool_name(tool):
    return tool.get('name') or tool.get('function', {}).get('name') or tool.get('toolSpec', {}).get('name')

instructions = payload.get('instructions') or payload.get('system') or ''
tools = payload.get('tools') or []
input_part = payload.get('input') or payload.get('messages') or []
deferred_tools = [
    tool
    for item in input_part if isinstance(item, dict) and item.get('type') == 'tool_search_output'
    for tool in item.get('tools', [])
]

print('## Meta')
print(json.dumps(meta, indent=2))

print('\n## Top-level sizes')
print('instructions chars:', len(instructions), 'rough tokens:', round(len(instructions) / 4))
print('top-level tools chars:', compact_json_chars(tools), 'rough tokens:', round(compact_json_chars(tools) / 4), 'tool count:', len(tools))
print('input/messages chars:', compact_json_chars(input_part), 'rough tokens:', round(compact_json_chars(input_part) / 4))
print('deferred tool count:', len(deferred_tools))
print('full payload chars:', compact_json_chars(payload), 'rough tokens:', round(compact_json_chars(payload) / 4))

print('\n## Tool schema sizes')
rows = sorted(
    ((tool_name(t), compact_json_chars(t)) for t in [*tools, *deferred_tools]),
    key=lambda row: row[1],
    reverse=True,
)
for name, chars in rows:
    print(f'{name:24s} chars={chars:5d} roughTok4={chars/4:6.0f}')

print('\n## Instruction sections')
markers = [
    'Available tools:',
    'Guidelines:',
    'Pi docs only when relevant:',
    '## User/local context',
    '## Helpful Information',
    'Current date:',
    'Current working directory:',
    'Web research workflow:',
]
positions = []
for marker in markers:
    index = instructions.find(marker)
    if index >= 0:
        positions.append((index, marker))
positions.append((len(instructions), 'END'))
positions.sort()

if positions and positions[0][0] > 0:
    print(f'{"prefix":32s} chars={positions[0][0]:5d} roughTok4={positions[0][0]/4:6.0f}')

for idx, (start, marker) in enumerate(positions[:-1]):
    end = positions[idx + 1][0]
    chars = end - start
    print(f'{marker[:32]:32s} chars={chars:5d} roughTok4={chars/4:6.0f}')
PY
```

## Measuring after prompt slimming changes

After editing prompt-slimming files, rerun Method B and compare:

- `instructions chars`
- top-level and deferred tool-schema sizes
- `full payload chars`
- individual tool schema rows

For this project, the relevant slimming files have been:

- `.pi/extensions/98-slim-provider-payload.ts`
- `.pi/extensions/99-lazy-tools.ts`
- `.pi/APPEND_SYSTEM.md`
- `.pi/extensions/01-omlx.ts` for local model/provider registration and recovery behavior

The measurements and tool-group description below are historical. For the maintained inventory, use [Pi extensions](PI_EXTENSIONS.md); rerun the measurement when comparing new changes.

## Last recorded reference point from 2026-06-19

After the SSH schema trim and safe-bundle trim, a fresh baseline capture showed roughly:

- Instructions: `3,083` chars
- Baseline tool schemas: `5,033` chars across 14 tools
- Full provider payload: `8,545` chars
- Rough static prompt/tool baseline: about `~2.1k` token-ish by chars/4

At that time the tool surface kept `maps`, `ssh`, and web/fetch tools always on while Minecraft bot control, GitHub CLI access, browser, Google, and session tools are lazy groups. Rerun Method B after prompt-slimming changes to capture a fresh exact component breakdown.

Previous pre-slimming captures were roughly:

- Instructions: `12,025` chars
- Tool schemas: `39,769` chars
- Full prompt-ish overhead: about `~13k` rough tokens

## Caveats

- Do not commit or publish captured provider payloads. They can contain local context, memories, and prompt text.
- The capture command starts a fresh non-session Pi run. It measures the baseline visible tool set, not optional groups loaded in an existing interactive session.
- Baseline currently includes project always-on tools such as `ssh`, web/fetch tools, `notify`, and `load_tools`; use `/load-tools` in an interactive session if you need to measure optional groups such as `github` separately.
- To measure exact provider tokens, use Method A after a real request. To see what contributes to size, use Method B.
- If prompt caching is active, use `effectiveInput = input + cacheRead + cacheWrite` for full effective input.
- Durable memory is explicit-only and does not mutate the system prompt. Load/search the `memory` tool when a task needs stored context.
- On OpenAI models with native deferred loading, newly loaded schemas appear inside `input` as `tool_search_output` items rather than changing the initial top-level tool prefix.
