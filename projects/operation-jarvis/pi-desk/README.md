# Pi Desk

One lightweight terminal workspace for the same ten Mac-hosted Pi Coding Agent
sessions, on **mac-mini-64 and mac-mini-16**. No browser, desktop
streaming, or VS Code dependency. The agents always run on mac-mini-64.
The Raspberry Pi client and its fullscreen adapter were retired on 2026-10-20.

## Provider quotas rollout — 2026-10-17

Codex/Claude quota-only files are installed on all three hosts. The backend is live;
220 local staged tests and 44 tests on each remote host passed. Existing main-Mac
viewers were deliberately left running: **close/detach all Pi Desk viewers, then
reopen `pi-desk`** to load the new renderer. Hosted agents/conversations continue.
No remote viewer was active. Current private tmux, settings, transport and unrelated
files are preserved. See [deployment evidence and rollback](DEPLOYMENT.md).

## Token rollout reversal — 2026-10-06

At owner request, source and installed status helper/tests are restored to exact
pre-rollout behavior; 202 tests passed. The initial rollback stopped before writes/
signals because a newer backend changed its inherited baseline; failure retained.
Fresh owner approval and verified newer baseline allowed a new helper/manifest-only
rollback and one scoped status-child reconnect. Ten fresh sanitized sessions and
unchanged supervisor/viewers/agents, unrelated installed files and all 18 service
records were verified. No backend credentials/policy or remote hosts were changed.
See [deployment status](DEPLOYMENT.md).

## Open it

```sh
pi-desk
```

This opens the shared workspace **in the current terminal**, just as `pi` opens
its TUI. Open a new terminal after installation for the PATH update, or run
`~/.local/bin/pi-desk`. On Macs, `~/Applications/Pi Desk.app` opens a dedicated
black Terminal window with 14 pt Menlo. Existing terminal profiles are untouched.
The app sets its own profile, not Terminal's default profile.

`pi-desk` is the portable terminal command. Multiple terminal viewers
are supported, with one elected status monitor per machine and failover on exit.

## Interface

The persistent top row is a violet-to-teal strip with lighter "glass" capsules on
it. A terminal cannot blur or blend, so `glass.py` computes each capsule's colour
from the strip directly behind it. One capsule holds each on-screen group of
sessions (all ten share one in one-session mode); quotas and shortcuts have their
own on the right. The visible group's capsule is lighter, and the focused number
sits in a solid purple bead (`#8D4CA3`), the same fill as the active pane's
`Session N` title pill. Other titles are violet-grey pills. tmux itself evaluates
the bead and the lit capsule, so they follow focus instantly.

The strip, capsules and pills use only cells that were already blank: every number,
icon, label and responsive breakpoint keeps its column. All header text meets VS Code's
default 4.5:1 contrast threshold at every position, preventing automatic recolouring;
the pane content background stays `#1e1e1e`. Pane lines, junctions and vertical
dividers are heavy single-stroke glyphs in one violet-grey (`#5D5372`), which VS
Code never recolours because it exempts line-drawing glyphs. tmux's half-border focus
indicator is disabled. While a new viewer waits for the shared monitor it shows the
bare strip. Old `group-N` displays keep the previous flat header.

VS Code draws the rounded capsule ends (`U+E0B6`/`U+E0B4`) itself, with no font to
install. Other terminals would need a patched font, so they get square ends in the
same cells. VS Code draws them only while that terminal tab is GPU accelerated. If a
tab loses acceleration (`Webgl lost context` in VS Code's `terminal.log`), the ends
turn into missing-character boxes: detach and reopen `pi-desk` in a new terminal tab.
`PI_DESK_CAPS=square` (or `round`), set before opening a viewer, overrides detection.

The row contains ten clickable session numbers and lifecycle icons, with shortcut
hints at the right. Capsule spacing counts toward hint shortening, and the space
after `PI-DESK` is omitted if it would hide a session tab, including sliding-tab
layouts. Hints shorten or disappear as space runs out; below 100 columns the
tabs tighten and the bead becomes square. Extremely narrow terminals show a sliding
subset with hidden-tab indicators, always keeping the focused session clickable;
Ctrl + ←/→ still reaches all ten sessions. Numbers use two digits; there are no
group labels. Running
sessions use the ten-frame Pi-style braille spinner (`⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏`) every
80 ms (0.8-second cycle), matching Pi TUI's default loader. Compacting uses the
same speed and direction; colour distinguishes the busy states. The palette is: running green, compacting neutral grey
`#8A8A8A`, idle purple, new cyan, offline grey, unknown amber. Static icons are
idle `●`, new `○`, offline `×`, and unknown `?` (including missing/unrecognised
states). `glass.py` lightens this palette, which the iPhone app shares, so it reads on
glass; hues are unchanged. The bead never covers an icon. This uses the existing
shared monitor, not terminal blink support. Animation frames reuse cached status
and viewer metadata; metadata/health checks retain their 500 ms cadence and the
host feed retains its three-second cadence. Frame deadlines stay independent of
snapshot refreshes, so metadata checks do not shift the spinner cadence.
Frames update only changed headers,
not the warning row or pane layout. With no busy sessions there are no animation
wakeups. Set `PI_DESK_SPINNER=ascii` before starting the elected monitor for a
single-cell ASCII fallback (`|/-\\`, idle `.`, new `o`, offline `x`, unknown `?`),
or `PI_DESK_SPINNER=off` for reduced motion: running/compacting become steady `●`
while static states retain their distinct icons.
These settings belong to that machine's shared monitor, not individual viewers. A second row appears only for
connection/diagnostic warnings and disappears when healthy, returning its terminal
row to the coding panes. Healthy diagnostic values are hidden.
Coding workspaces adapt automatically to the terminal width, keeping the selected
session visible and focused. No extra menu pane. Last selected session is restored
independently on each machine.

### Pi update indicator — 2026-12-12

Like the oMLX update dot in jarvis-app, a glyph after `PI-DESK` shows when the Pi
Coding Agent behind the ten sessions needs attention; nothing is shown otherwise:

| Header | Meaning | Action |
| --- | --- | --- |
| green `↑` + `Pi ↑1.10.0` | pi.dev has a newer release than the installed one | F10, then `u` |
| amber `↻` + `Pi 1.10.0 ↻2/10` | installed, but 2 sessions still run an older release | F10, then `y` |

The glyph takes two cells and never turns complete tabs into sliding tabs. The
right-hand label yields before provider quotas; hints yield first. Clicking the
glyph or label opens the same prompt as F10. jarvisd checks
`https://pi.dev/api/latest-version` (Pi's own update source) hourly, retries
failures after ten minutes, and treats a check older than three hours, a failed
check or an older host as **no update**. Installed version: the managed launcher's
`~/.pi/agent/install/current-version`. Per-session versions come from the status
extension (`piVersion`); sessions that have not restarted since it was added do
not report and are not counted. The check never downloads or installs anything.

### Codex and Claude quota in the header

The header shows **remaining** account-wide quota for both subscriptions, using
jarvisd's sanitized cache. Each provider is identified by a text logo instead of
its name (2026-12-16): Codex's `>_` prompt in lilac and blue, and Claude's spark `✻`
in coral, both bold. Each provider has its own capsule. Example text:

```text
>_ 68%↻2d4h 91%↻48m   ✻ 98%↻2d4h 20%↻4h12m
```

Each provider shows its **weekly** gauge first, then the **five-hour** window;
`↻` precedes the time until that window resets (`2d4h`, `4h12m`, `48m`, `<1m`).
The five-hour countdown never reaches days, which tells the windows apart. A
Codex main gauge that is not weekly keeps a prefix (`M:` monthly, `30d:`). `p`
after a Codex five-hour value means enforcement is paused (tracking only).
Missing windows/reset times show `n/a` / `?`. Claude has only the overall weekly
and five-hour windows, not model-specific limits. A stale, unavailable, inactive
or signed-out provider shows a **grey** logo and the state (`✻ stale`).

As space runs out, shortcut hints yield first, then the inline label shortens:
one-unit resets (`↻2d`, `↻4h`), then percentages only (`>_ 68% 91%   ✻ 98% 20%`).
If even that cannot fit beside the session tabs, the viewer adds a quota row with
full resets, or one row per provider on narrower displays. Warnings retain their
own row. Session tabs and pane identities are untouched. Physically tiny terminals
clip safely instead of overwriting controls. Every logo glyph is one cell in Menlo,
VS Code and Pi Desk's tmux (`test_cell_widths.py`). Clicking the label opens a
client-scoped detail message that names both providers with exact resets.

Each actual percentage is bold white at 30% or more, and white on a solid red chip
(`#C62835`) below 30%; labels, punctuation, countdowns and unknown/stale states stay
grey. (The iPhone app and old flat headers use purple and red text.)
Each provider expires independently after 15 minutes using its original checked
timestamp. A passed reset shows `due`, never invented replenishment. One failed
provider does not hide the other or Pi session status.

The same three-second host state stream now carries `codexQuota` and
`claudeQuota`; there are no client-side provider calls or model probes.
No credentials, account details, raw errors or conversation contents leave the host.
Older viewers ignore the additive field; older hosts show Claude unavailable.

After updating Python files, detach **all viewers on the updated machine** with
Ctrl+A then d, and reopen `pi-desk` so the elected monitor loads the new renderer.
Hosted agents and their conversations keep running. Remote installs require the
same source update separately.

### Responsive layout

| Terminal columns (initial open) | Maximum visible sessions | Groups |
| --- | --- | --- |
| 1–88 | 1 | Selected session only |
| 89–133 | 2 | 1/2, 3/4, 5/6, 7/8, 9/10 |
| 134+ | 3 | 1/2/3, 4/5/6, 7/8/9, 10 alone |

The default target is 44 columns per pane plus one column per divider. A 110×45
terminal shows two panes; a 184×45 terminal retains three panes. Panes remain horizontal; terminal height
controls content height, not the group size. Resizing or changing terminal font
size automatically regroups after approximately 180 ms without further size
changes. Shrinking uses the table boundaries; growing requires four extra columns
(93 for two, 138 for three) to avoid oscillation at a boundary.

Focus is preserved: session 5 stays selected through `4/5/6` → `5/6` → `5`.
The session capsules follow the group size and merge into one in one-session mode;
the title and right-hand spacing remains when space permits.
The final group is not padded with empty panes. Each viewer has a private local
display workspace, so a narrow window cannot rearrange another wider window.
Existing display attachment processes are parked in hidden windows and reused
when groups change; opening additional groups creates their attachments lazily.
Group changes batch pane moves, ordering, focus and readiness updates into one
tmux command queue, with one final layout equalization, to reduce intermediate
redraws. tmux can still deliver resize notifications; this is not a guarantee of
flicker-free rendering. Closing a viewer removes only that viewer's display
workspace, never the agents. Each private viewer enables session-scoped tmux
`destroy-unattached` after its first display attaches, so the last display's exit
also cleans up parked connections when Python shutdown handlers cannot run.
Newly starting, still-unattached viewers are not auto-destroyed. On startup, a
serialized orphan sweep removes only tagged viewers older than two minutes with
no display attached and a positively dead owner PID; attachment and identity are
rechecked inside tmux before deletion. Live, ambiguous, and untagged legacy
workspaces are retained for explicit inspection. You may close or kill the terminal
and run `pi-desk` again; graceful detachment is not required. On macOS, startup probes
only the display server. If terminal output is wedged after a close/kill, it
verifies the current user's exact Pi Desk socket and server, then clears only
that server's terminal-output queues until the read-only probe responds. This
also covers a VS Code terminal that still appears live after its display client
has disappeared. Recovery may take a few seconds and discard pending display
bytes; it never signals/restarts agents, kills a server, changes terminal
settings, or retries a potentially partially executed workspace mutation. Healthy
live displays are not flushed by this fallback. A hard kill before the first
attachment can leave display panes until the next guarded startup sweep; it does
not end the hosted conversations. Unrecoverable stalls
still produce a bounded error instead of restarting agents.

To tune the target pane width, set `PI_DESK_MIN_COLUMNS` before opening a viewer:

```sh
PI_DESK_MIN_COLUMNS=60 pi-desk  # prefer wider panes (the original thresholds)
```

Accepted values are 20–300; invalid values use 44. Each viewer retains its own
setting until it closes.

| Control | Action |
| --- | --- |
| Click a number | Open its current-size group and focus that session |
| Ctrl+A, then g | Selection alternative for Mac function/media keys |
| Ctrl + ←/→ | Previous/next session, crossing group boundaries |
| Click a pane | Focus that pane |
| F10 or Ctrl+A, then Shift+R | Confirm in the top bar, then restart in the background; with an update available: `y` restart, `u` update Pi then restart, `n`/Esc cancel |
| Ctrl+A, then d | Leave this viewer; agents keep running |

Clicks and numbered selections within a ready visible group use a focus-only path,
validating current pane indices, session tags, liveness and responsive capacity
before switching focus. Stale, dead, missing or out-of-group panes still use the
normal recovery/regrouping path; healthy selections do not equalize the layout.

Navigation stops at 1 and 10. Plain arrows are unchanged. Font/fullscreen controls
belong to the terminal: Cmd+Plus/Minus and Ctrl+Cmd+F on macOS; Ctrl+Plus/Minus and
Alt+F11 in the Pi desktop. The Pi retains 1080p, 14 pt DejaVu/Noto Emoji and a black
background. The Mac app requests a 173×47 terminal; ordinary CLI usage preserves
the user's terminal size/profile.

### Selecting and copying text

Drag normally to select text; releasing the mouse keeps the highlight. Selection
snapshots only the outer viewer pane, even when the nested agent terminal requests
mouse input. That pane's display stays steady while selected; agents and other
panes continue running. Click a pane, divider or header to dismiss and resume the
live view. A session-header click also focuses that pane's prompt. Typing while a
mouse selection is active dismisses it and sends the full input to the prompt,
including the first character. Escape or Enter dismisses without copying or
submitting. Double-click selects a word; triple-click selects a line. Ordinary
keyboard-entered tmux copy mode keeps its original controls. Layout/font changes
can still invalidate or reshape terminal selections; this is not a browser DOM
transcript.

For **Cmd+C in local macOS VS Code**, install the optional
[vscode-selection bridge](vscode-selection/README.md). Cmd+C copies without clearing
the highlight, and native Option-drag selections retain VS Code's built-in copying.
The bridge applies only to a terminal titled exactly `pi-desk`; normal terminals
and editors are unchanged. No hosted-session configuration or restarts are needed.
Without the bridge, use tmux's ordinary copy-mode keyboard controls. On macOS the
Pi Desk display uses `pbcopy`; other terminals/platforms retain tmux's normal
clipboard transport. Remote-shell clipboard behaviour is described in the bridge
README. The shared installer ships the bridge but never installs it automatically
or rewrites VS Code settings.

### Character widths

The viewer's tmux counts cell widths per codepoint, matching VS Code's xterm.js:
Indic/Thai/Sinhala spacing vowel signs (Unicode `Mc`) are one cell each, and
emoji + VS16 (`⚠️`) is one cell. tmux 3.7's default clustering counted `বাংলা`
as 2 cells where VS Code draws 5; that overflow wrapped the bottom-right cell
and scrolled the whole terminal (missing header, garbage bottom rows).
Settings: `codepoint-widths` and `variation-selector-always-wide` in
`config/tmux.conf`; regression test: `test_cell_widths.py`. Hosted agent tmux is
unchanged, so affected lines may still misdraw inside one pane until redrawn.
Multi-codepoint emoji (ZWJ families, skin tones, flags) still differ.

### Terminal tab title

Pi Desk sets the outer terminal title to `pi-desk` while its tmux viewer is attached,
independent of coding-pane titles or the selected session. tmux saves/restores the
previous title on attach/detach in supported terminals, including VS Code.

VS Code normally labels tabs by process name, which shows `Python` for the launcher.
Set `"terminal.integrated.tabs.title": "${sequence}"` in the workspace's
`.vscode/settings.json` so terminals display app-supplied titles instead (with a
process-name fallback if no title is supplied). This is workspace-only, not a
global VS Code setting; other terminals also use their normal shell/app titles.
Manually renamed tabs retain their explicit names. `.vscode/` is local/ignored in
this repository, so apply the setting separately in other workspaces or clones.

### Links in VS Code's terminal

Pi Desk advertises OSC 8 hyperlink support to VS Code (`TERM_PROGRAM=vscode`)
without assuming every `xterm-256color` terminal supports embedded links. After
updating, detach with Ctrl+A then d and run `pi-desk` again to apply the viewer
capability; agents keep running. To enable embedded Markdown links in an already
running Pi session, set **Terminal → Hyperlinks** to **true** with Pi's `/settings`,
then run `/reload` in that session. Pi caches terminal capability detection, so
reopening the viewer alone may not update a running agent. Use VS Code's normal
link gesture (Cmd-click on macOS). Plain URL detection is provided by VS Code.

## Start/restart agents without VS Code

```sh
pi-desk restart            # press Enter to confirm; Ctrl+C to cancel
pi-desk restart --dry-run  # preflight only, no changes
pi-desk restart --update   # run `pi update` (Pi only) first, then restart all ten
pi-desk restart --update --dry-run  # preflight + update guard, no changes
```

**Update, then restart (`u`).** Shown only while an update is available. On
mac-mini-64 the helper (`--update-pi`) first runs the normal ten-session preflight,
then refuses before any change if a live session might still run a release other
than the installed one: `pi update` deletes every release except the new one and
the one running the update, and a busy session waiting for idle could crash on a
lazy import. Sessions reporting `piVersion` must match; older ones must have started
after `current-version` last changed (whole-second `ps` start time; ties refuse).
It then runs `.pi/scripts/pi-cli update` from the home directory (Pi only, no
extensions, no terminal, 10-minute limit), requires exit 0, a valid new
`current-version` and a matching `pi --version`, and only then restarts all ten
exactly as `y` does; respawned panes load the new release through the launcher.
A session that restarts but reports another release fails that slot. Any failure
before the restart says **no sessions were restarted**; Pi's staged install keeps
the previous release active. If Pi is already current it simply restarts. `u`
while a restart is running is refused (`y` keeps requeueing ready sessions).
Progress shows `Restart: updating Pi 1.9.1…`, then the usual counts; Pi's own
output is kept in `restart.log` as `update-log:` lines. Rollback: Pi keeps the
previous release, so `echo 1.9.1 > ~/.pi/agent/install/current-version`, then F10
and `y`.

F10 asks for confirmation in the top bar, then runs in the background with
progress in the top status area; session navigation and input remain available.
Labels identify sessions explicitly, e.g. **Waiting for idle: session #1** and
**Restart failed: session #3** (session IDs, not counts); **8/10 ready** is a count.
Completion/failure stays visible for 60 seconds. Full helper output is saved locally
to `~/.local/state/pi-desk/restart.log`; shortcut/launcher diagnostics are appended
to `~/.local/state/pi-desk/restart-dispatch.log`. Shortcuts never print command output
into a coding pane or open tmux's error-output viewer. Real failures still appear in
the progress status/logs and retain nonzero exit codes for direct CLI callers.
Repeated confirmed F10 requests requeue sessions already marked ready, without
launching another helper or resetting waiting/restarting sessions. Requeued sessions
get their own 30-minute idle wait and the same identity/status safety checks; failed
slots are not retried. Rapid duplicate requests coalesce while a slot is queued or
starting. The original worker keeps its progress/log. A worker started before this
feature was installed cannot accept requests; let it finish first. The terminal
command above remains interactive (and does not provide this F10 control channel).
Both delegate to the host's existing
`jarvis-mobile-vscode-restart.py --all` helper rather than duplicating its safety
logic. All ten identities and status records must pass preflight. Stale, unknown,
or ambiguous status blocks the operation. Each busy session waits until idle
(up to 30 minutes); idle sessions restart immediately and startups overlap.
Each slot's identity, conversation path and fresh status are rechecked before
respawn. A changed conversation or PID fails that slot rather than guessing.
This is polling, not an input lock: avoid sending new work during the restart.
Existing conversations resume by explicit session path; initially missing/dead
slots start fresh. This affects **every** viewer. Progress counts verified ready
sessions, regardless of completion order. Partial failures are reported, other
slots continue, and failures are never automatically retried. In the interactive
terminal command only, Ctrl+C cancels remaining work, but does not undo
already-started restarts.

Opening Pi Desk, switching groups, recovering SSH, and closing a viewer **never
restart agents**. If hosted slots are absent, explicitly use start/restart after
reviewing the confirmation. Existing VS Code tasks remain available as fallback;
they have not been removed or changed.

## Shared app, explicit transport

Installed source: `~/.local/share/pi-desk/` on every machine.
Private machine configuration: `~/.config/pi-desk/client.json`.

| Machine | Backend | Hosted sessions |
| --- | --- | --- |
| mac-mini-64 | `local` | Its existing `jarvis-mobile` socket |
| mac-mini-16 | `ssh` | mac-mini-64's same socket |

There is no hostname guessing. A missing config retains the original SSH default;
invalid configuration fails closed. SSH uses the existing alias/keys, strict host
verification, no agent/X11/port forwarding, bounded connect/keepalive timeouts,
and automatic attachment/status reconnection. No keys or credentials are copied.

The separate **local `pi-desk` tmux socket** holds only display panes. Hosted
attachments use `-E -f ignore-size`: they do not update the host's tmux environment
or detach existing clients. No host resize/layout commands are issued by the
viewer. **tmux sizing caveat:** when *all* attached clients have `ignore-size`,
tmux can fall back to the latest client's dimensions and reflow a hosted pane.
The flag is not an absolute guarantee against reflow; this was observed during
Mac acceptance. Agent identities/conversations are unaffected. Only local display
panes are regrouped and equalized on terminal resize. Display panes remain stable
through regrouping, but different viewers still attach to the same underlying
agents and can encounter that host-side reflow caveat.

## Status and diagnostics

Running green, Idle purple, New cyan, Compacting vivid orange (`#FF7A00`), Offline
grey, Unknown muted amber. Compaction's exact RGB is mirrored by the JARVIS app's
shared phone/Watch/Home palette; the app's native animation is unchanged.
The host projects numbered lifecycle labels from the existing trusted-loopback
jarvisd endpoint every 3 seconds. Local viewing uses a local subprocess; remote
viewing streams the same installed helper over SSH. No transcript data is sent
by the status stream. Samples older than 15 seconds become Unknown; a stream
silent for 12 seconds is retried. Failures never imply that the host is off.
The shared monitor fetches selection and viewer metadata in one tmux client call
per tick. Changed global and viewer headers are written with at most one further
client call through a short-lived private command file, avoiding tmux's argv-size
limit. Unchanged headers and saved selections are not rewritten; closed viewers
are skipped at execution time. Polling intervals and warning-row behaviour are
unchanged.

Diagnostics show local/SSH mode and local load on macOS (10-second sampling,
25-second expiry); other platforms report diagnostics unavailable. No radio scans,
new ports, privileged health commands or logs.

## Install/update

Python 3.9+ and tmux 3.3+ are required. Macs can install tmux with Homebrew. The
remote client must already have a working, trusted `mac-mini-64` SSH alias.
From a reviewed source/staging directory:

```sh
# Primary Mac only:
python3 install.py --backend local

# Secondary Mac:
python3 install.py --backend ssh
```

No installer starts/restarts hosted agents. Mac installation
does not touch system services, Terminal defaults, VS Code tasks or other apps.
Only an explicit PATH line is appended to `.zshrc`.
The host repository path for maintenance can be set with `--project-root`.

Close and reopen **all local viewers** after updating Python code so the elected
status monitor also uses the new renderer. Existing fixed-group viewers are not
live-migrated or forcibly detached. Remote installations must be updated separately. If resetting display panes is needed,
stop only the dedicated `pi-desk` socket, **never `jarvis-mobile`**.

## Implementation

- `cli.py`: common `pi-desk` entry point and confirmed maintenance.
- `backend.py`: validated local/SSH commands and cleaned nesting environment.
- `connect.py`: reconnecting attachment; `connect.sh` is a compatibility shim.
- `desktop.py`, `core.py`: UI, selection, shared status stream and pane recovery.
  Each viewer watches its terminal dimensions without idle subprocess polling.
- `layout.py`: width policy, hysteresis, group mapping and navigation shapes.
- `workspace.py`: private viewer workspaces, focus-preserving pane parking/reuse,
  and display-only cleanup. Legacy fixed-group helpers remain for old viewers.
- `native_navigation.py`: in-tmux, in-group arrow switching with live pane validation;
  the status monitor saves selection in the background. Cross-group keys reconcile
  the display through Python, as do missing/dead-pane repairs.
- `navigate.py`: fallback for adaptive and legacy workspaces.
- `health.py`, `status_stream.py`: bounded diagnostics and host lifecycle/quota projection.
- `provider_quotas.py`: logo-led dual-provider labels, two-unit reset countdowns and narrow-viewer rows.
- `codex_quota.py`: shared sanitized quota wire contract, independent freshness, colours,
  responsive labels and reset-countdown details.
- `install.py`: common deployment, manifest and allowlisted rollback copies.
- `config/`: shared tmux configuration and Mac Terminal launcher.

## Backups, rollback and verification

Private rollback copies: `~/.local/state/pi-desk/backups/<UTC timestamp>/` on each
machine. All earlier backups remain intact. Shell profiles are **not** copied
because they may contain secrets; undo only the exact line marked `# Pi Desk CLI`
if removing the command. No credentials, IRKs, SSH configuration or transcripts
belong in Git or project backups. Historical source archive: [`backups/`](backups/).

To roll back, close Pi Desk viewers, restore
reviewed app/config/launcher files from that machine's backup or install a known-good
source revision with the correct backend. Do not blindly extract over `$HOME`.
An initial Mac install can be removed by deleting its dedicated app, launcher and
configuration, and removing the exact added PATH line; leave hosted sessions alone.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_pi_desk test_responsive
sh -n connect.sh
pi-desk --help
tmux -L pi-desk list-clients -F '#{session_name} focus=#{@pi-desk-session}'
```

Tests use isolated sockets, temporary state and sleep processes, never real agent
restarts. Deployment results and acceptance limits: [DEPLOYMENT.md](DEPLOYMENT.md).
