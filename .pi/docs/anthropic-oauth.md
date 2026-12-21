# Anthropic subscription extension in JARVIS

Last checked 2026-12-17: the checkout still matches upstream 0.3.11
(`443f24a`, also the npm `latest`). The current Pi install is 1.10.0; the
last functional verification remains 2026-12-06 on Pi 1.8.0.

Use the original [leohenon/pi-anthropic-oauth](https://github.com/leohenon/pi-anthropic-oauth)
extension, without a prompt-sanitizer fork. The installed upstream revision is
`443f24abcaf3001d1b329439188c317da69a64d9` (package version `0.3.11`,
2026-11-18). The October rollout used `2e81a0a2a2d869f9fb96f0bae58020a07b775d3d`
(`0.3.1`).

## Local setup

The checkout is `~/.pi/local-packages/pi-anthropic-oauth-ios3`; its name
reflects the initial slot-3 test, not a restriction to that slot. The checkout
and its dependencies are local, not included in this repository. Do not commit
OAuth credentials.

- **Source:** `master` tracks upstream with no local commits or source changes.
  It was last updated on 2026-12-04 by fast-forwarding `master` and reinstalling
  dependencies; sync with upstream was re-verified on 2026-12-17. Restart
  sessions after an update.
- **Dependencies:** `node_modules` is an ordinary `npm install`, no longer a
  symlink into a Pi release, so removing an old Pi release does not affect it.
  The only runtime dependency is `@anthropic-ai/sdk`. Pi maps
  `@earendil-works/*` imports to its own copies, so the copies npm installs
  there as peer dependencies are not the ones that run.
- **Leftovers:** five untracked files from the October test remain in the
  checkout (`SESSION-TEST.md`, `deploy-tmux.py`, `start-tmux.sh`,
  `tmux-deployment.json`, `self-restart.log`). Nothing in this repository
  references them; sessions load the extension through `.pi/settings.json`.

Merge the following into the gitignored `.pi/settings.json`. Retain existing
extension entries, enabled models and defaults. Replace the extension path with
the absolute path to the local checkout. The thinking levels are the current
preference on this machine, not a requirement.

```json
{
  "extensions": ["/absolute/path/to/pi-anthropic-oauth/src/index.ts"],
  "enabledModels": [
    "anthropic/claude-opus-5-6",
    "anthropic/claude-sonnet-5-6",
    "anthropic/claude-haiku-5-5",
    "anthropic/claude-fable-5-2"
  ],
  "modelThinkingLevels": {
    "anthropic/claude-opus-5-6": "xhigh",
    "anthropic/claude-sonnet-5-6": "xhigh",
    "anthropic/claude-haiku-5-5": "xhigh",
    "anthropic/claude-fable-5-2": "xhigh"
  },
  "warnings": {
    "anthropicExtraUsage": false
  }
}
```

Launch through `.pi/scripts/pi-cli`. It exports
`PI_ANTHROPIC_OAUTH_REWRITE_MODE=technical-safe`, including on normal tmux
restarts. Invoking stock `pi` directly without that environment would leave the
extension using its default `aggressive` rewrite mode. The launcher does not
change Codex/oMLX model defaults or patch Pi itself.

Authenticate through `/login`, choosing Anthropic and the "Claude Pro/Max"
method. Credentials use normal Pi storage (`auth.json`). The extension creates
`~/.Claude Code` → `~/.pi` if it is missing. Use `/model` or model cycling to
switch between Claude, Codex, and local models. Use `/reload` for settings
changes; restart through the launcher when its environment settings change.
Resume a saved conversation with `--session <path|id>`. In Pi 1.8.0
`--session-id <id>` opens that session in the current directory, or creates it.

## Verified and limitations

- **2026-12-17, revision check only:** checkout `master` matches upstream
  `origin/master` at `443f24a` (0.3.11), and npm `latest` is also 0.3.11
  (2026-11-18). No functional re-test; the current Pi install is 1.10.0, which
  the peer range (`>=0.86.0`) covers.
- **2026-12-06, 0.3.11 on Pi 1.8.0:** with `technical-safe`,
  `anthropic/claude-fable-5-2` served a long tool-using session. This note
  records no separate check of the other three models on this revision.
- **October 2026, 0.3.1:** the original extension with `technical-safe` served a
  Claude request and supported Claude/Codex switching in the user-tested slot-3
  session. All three Claude 5.5 models were verified in `/model` in the nine
  other panes during the persistent-settings rollout; no billable test requests
  were sent by that rollout. This is not comprehensive tool or provider testing.
- **Prompt rewriting is not full preservation.** `technical-safe` leaves `Pi` /
  `pi` alone next to `/`, `\`, `.`, `@`, `:`, `_` and `-`, which protects paths
  and technical names; other standalone occurrences become `Claude Code`. In
  every mode the extension also drops any system-prompt paragraph that contains
  "you are pi" (in any case), `pi-coding-agent`, or `badlogic/pi-mono`. Keep
  those strings out of any system-prompt paragraph Claude needs to see.
- **Payload hooks do not run on Claude.** The extension never calls Pi's payload
  hook, so `before_provider_request` handlers such as
  `98-slim-provider-payload.ts` have no effect on Claude requests. See the
  Claude caveat in [`SYSTEM_PROMPT_TOKEN_AUDIT.md`](SYSTEM_PROMPT_TOKEN_AUDIT.md).
- **No local patches.** Upstream sets the SDK's `maxRetries` to 0, so rate-limit
  errors reach Pi and Pi handles the retry. The earlier blanket pass-through
  sanitizer was rejected by Anthropic and was discarded. No custom sanitizer or
  Pi version-lock guard is retained.
- The warning setting only hides Pi's generic OAuth notice. It does not change
  billing or guarantee included-plan access. Keep usage credits disabled unless
  separately authorized. Anthropic controls acceptance and billing policy.
- The local settings and credentials remain gitignored. This note records the
  configuration without force-adding machine-specific settings or secrets.

## Removal

Remove the local extension entry and the four model IDs and their overrides from
project settings, remove the rewrite-mode export from the launcher if no longer
needed, and restart affected sessions. Leave unrelated settings and credentials
untouched. The `~/.Claude Code` symlink stays until deleted by hand.
