# Basement presence keyboard/mouse lighting watcher

## Current automatic recovery policy (2026-10-20)

[Recovery policy and verified rollout](../../AUTOMATIC_RECOVERY.md) supersedes the
manual-clear instructions in the historical sections below. Keyboard/mouse journals
recover only after writer/callback-idle proof; LED uncertainty requires authenticated
power readback, and display uncertainty requires actual lock/power observation under
its helper lock. Later fresh-presence ticks select current intent. No old command is
replayed, no uncertain result becomes fabricated success, and deliberate Off remains
Off. Identity, permissions and storage problems require actual repair, not a flag reset.

## Active components

- Local user LaunchAgent **`com.jarvis.ajazz-keyboard-watch`** runs `watch.py --watch` for both the AK820 and Razer, using one age-adjusted presence snapshot per poll.
- Private JARVIS scheduler job **`Computer presence`**, ID **`job_2cce9751d483`**, runs `watch.py --alerts` every minute using `__direct_stdout__`. Scheduled runs only relay alerts and check watcher health; they never send device commands. **Explicit enable/disable now also starts/stops the existing watcher**, through the scheduler backend's fixed-ID lifecycle hook. Disabling first writes the owner-only runtime `paused.json` marker (`paused: true`), so jarvisd's `keyboard-watcher` heartbeat check reports **paused** (neutral) instead of failed; a verified enable writes `paused: false`. Disabling persists the launchd disable flag across logins; enabling reuses the installed plist and Python 3.13 override. Other jobs are unaffected.
- The previous minute-based lighting job (`job_bf8f4ff68cb5`) was disabled and removed. No duplicate lighting scheduler remains.
- The watcher was explicitly authorized by the owner. No collector/backend service or global scheduler cadence was changed; no new BLE scan or keyboard backend route was added.

## Shared away guard (owner-requested 2026-12-01)

False BLE "away" readings (phone advertising gaps while seated) were locking the Mac
and switching lights off. **Every away action now uses one rule**, `away_guard.py`:

- **Six consecutive fresh away checks** (about 15 s at the 3 s cadence), and
- **no keyboard/mouse/trackpad input in the last 30 s**
  (`CGEventSourceSecondsSinceLastEventType`, HID state, any input type).

| Device | Away action guarded | Counter |
|---|---|---|
| Keyboard (AK820) | white ripples | `keyboard-away.json` |
| Mouse (Razer) | logo off | `mouse-away.json` |
| LED strip | power off | `led-away.json` |
| Displays | lock + display sleep | `away_checks` in `display-state.json` (read by android-monitor) |

An input veto keeps the count, so the action happens once input has been idle 30 s
and presence still says away. Nearby, unknown/stale or a polling gap over 30 s resets
the count; a repeated timestamp does not advance it. Unreadable idle time does not block. Corrupt counter files reset to zero, which only
delays an away action. Nearby/arrival behaviour (two-check gate) is unchanged.
Constants: `AWAY_CHECKS`, `INPUT_GUARD_SECONDS`, `MAX_GAP` in `away_guard.py`.

The **arrival greeting** uses the same input signal: an absence only counts from
the later of the BLE away reading and the last input, so input during a false away
prevents a "Welcome back, sir" while seated. Its 30 s absence rule is unchanged.

## Behavior

The watcher calls the existing authenticated `presence/status.py` client once per pass, runs the four independent device controllers concurrently, sleeps three seconds after every controller has finished, and repeats. Slow requests still extend the interval; there is no overlapping/catch-up loop. No model calls are involved.

### Parallel device controllers

- A fixed four-worker thread pool inside the existing watcher runs keyboard,
  mouse, displays and LED strip concurrently. It is reused across passes; no new
  daemon, scanner, service, poll rate or device policy is introduced.
- Snapshot fetch/copy/validation is protected by a short mutex. Each worker gets
  its own age-adjusted copy of the one authenticated snapshot. Hardware execution
  is outside that mutex; each controller retains its pre-write freshness checks,
  durable pending markers, cooldowns and independent files/fault state.
- Alert/diagnostic results are merged by the coordinator in stable controller
  order only after all workers settle. Presence-failure diagnostics are guarded
  by the snapshot mutex, so only one fetch/failure diagnostic occurs per pass.
- The watcher singleton and outer `cycle.lock` remain held while workers execute.
  Even a worker exception or partial submission failure waits for every started
  worker before returning/raising. No overlapping passes, cancelled/replayed
  commands or automatic uncertainty acknowledgements.
- Monitor wake no longer waits for keyboard/mouse/LED completion within its pass.
  The display worker still performs **lock → verify lock → sleep** sequentially;
  six fresh departure checks, the backend nearby hold and the greeting's
  three-minute cooldown are unchanged. Initial nearby still does not wake.
- This removes inter-device dependencies, **not** Bluetooth/polling delay. The
  next pass and optional greeting evaluation still wait for the slowest worker.
  An explicitly requested LED diagnostic probe remains a serial preflight.

Validation: 208 offline keyboard/watcher tests pass, including 15 dedicated
concurrency tests repeated 20 times (300 additional test executions). Tests use temp state
and mocked commands: barriers prove all four device commands overlap, monitor
wake proceeds while lighting is blocked, copies/alerts are isolated, and the
cycle lock survives failures until all started work completes. Pending faults,
no-replay behavior, stale rejection and six-check departure gating are covered.
Live deployment verifies process/heartbeat/controller state, not physical parallel
arrival timing; a real walk-away/return acceptance test remains owner-controlled.

- **Two-check arrival (all controllers):** the watcher needs two distinct consecutive fresh basement `nearby` checks, at most 15 seconds apart, before keyboard, mouse, LED strip, monitor wake or arrival notices act. A first `nearby` after away, unknown/failed presence, a gap or a fresh gate holds every controller untouched for that pass (heartbeat stays healthy). Away and failed readings are unchanged and pass through immediately; a held lone `nearby` does not reset the monitor's six-check departure count. State: private `presence-gate.json`; corrupt state fails closed to one extra hold.
- **Either device nearby:** confirmed basement `nearby` resumes randomly selected liked effects, white `#FFFFFF`, highest brightness, medium speed. Ordinary effect changes remain at least 60 seconds apart, excluding presence transitions. Do not repeat the last successful coloured rotation effect.
- **Both away:** once the shared away guard confirms (six checks + 30 s input idle), applies **`ripples`, `#FFFFFF`, `highest`, `medium`, `left_to_right`** once. Repeated away checks and watcher restarts do not resend a successful away profile. Black RGB is no longer the requested away behavior.
- The collector's **10-second nearby hold remains unchanged**, plus up to roughly three seconds publishing latency. The watcher reacts within a few seconds of a fresh backend transition under normal conditions. This is not literally instant departure detection.
- The old extra two-check keyboard debounce is bypassed by the watcher. Arrival/away transitions can send a report between minute-spaced rotations; a three-second minimum spacing still prevents overlapping/catch-up bursts.
- Unknown, stale, invalid, missing or failed presence leaves lighting unchanged. A valid sample must have `stale: false`, age 0–15 seconds; age is rechecked immediately before sending after state persistence. Other-room estimates never override basement.
- BLE proximity is an estimate, not proof of human location. Devices left behind can retain nearby; radio dropouts can cause false departures.
- `away_applied` and `last_effect` are last successful requests, **not lighting readback**. Manual/external changes are not detected.
- Keyboard `breath` remains one of the nine liked effects, per the owner's clarification.
- **Mouse nearby → steady; away → off. Never breathing.** `mouse_cycle.py` allowlists only these two effects. The owner's default mouse brightness is **20%**, applied and acknowledged via the bridge. Presence transitions preserve that brightness; they leave DPI and polling untouched. Brightness is not reasserted on every poll or verified across power loss. No repeated command for unchanged presence or a watcher restart; a fresh presence transition can send one command after the three-second cooldown. Unknown/stale presence leaves the mouse unchanged. Away → off waits for the shared away guard.
- Mouse and keyboard use separate persisted state/faults and separate daemon journals. A keyboard command failure does not prevent a fresh, safe mouse update. The snapshot's age includes fetch latency and elapsed worker time; each controller refuses a snapshot that has aged out. The mouse no longer waits for keyboard completion.

## Mac arrival greeting

Owner-approved Home **Automatic Voice** support is activated on 2026-10-05 EDT
with the shared unsolicited-speech policy initialized On, the required-policy
flag/common root installed, and native build 254 verified on phone/Watch. Source
opt-in and cooldown were preserved; no greeting test ran. It does not disable the
Computer presence scheduler or desk controllers. Off discards absence arming,
On requires a fresh event, and generation checks prevent pending speech across
Off/On. Cooldowns remain intact. See [Home cards and activation boundary](../../jarvis-app/docs/home-automations.md).

`arrival_cycle.py` runs after the existing controllers using their shared basement
snapshot. `arrival-config.json` containing `{"enabled": true}` opts in. The minute
Computer presence job remains an alert relay; its schedule is unchanged.

- After at least 30 seconds of continuously fresh away checks, the first fresh
  nearby check attempts **“Welcome back, sir”** through the Mac PowerConf room client,
  subject to a **180-second cooldown between dispatch attempts**. The last attempt
  is persisted before dispatch and survives watcher restarts. Skipped/uncertain
  delivery still consumes the cooldown; future or invalid timestamps fail closed.
- A return during cooldown consumes that absence without speaking. There is no
  delayed greeting when the timer expires while seated; a new qualified absence
  and return is needed. The existing 30-second absence qualification is unchanged.
- Startup/restart, unknown/stale/negative-age samples, backwards time, and gaps
  over 15 seconds reset absence qualification. No startup arrival greeting.
- `arrival-state.json` is saved before asynchronous dispatch; uncertain delivery
  is never retried. A new confirmed absence is required for another attempt.
- A token-authenticated loopback request targets only port 8793, using the private
  Mac room environment. Busy/offline clients skip. Pending notices expire after
  four seconds and are consumed once; client synthesis has a six-second deadline.
  Follow-up listening is protected; normal stop/cancellation remains available.
- `arrival-results.json` retains at most 16 sanitized dispatch outcomes. Accepted
  means handed to the room server, **not proof of audible playback**. No model call,
  speaker fallback, new scanner, or change to existing device policies.
- Disable with `{"enabled": false}` under `cycle.lock`; this prevents future
  requests but does not cancel speech already dispatched.

## Desk LED strip presence power

`led_cycle.py` adds the registered security alias `led-strip` (Tapo L930-5) to
this same watcher and shared basement snapshot. Enabled on this installation by
owner request. The current one-minute scheduler job is named **Computer presence**
(`job_2cce9751d483`); it remains an alert relay, not a second controller.

- Fresh nearby requests on. Fresh away requests off only after **six consecutive fresh
  away checks** (about 15 s; owner-requested 2026-12-01, `AWAY_CHECKS` in `led_cycle.py`)
  **and** no keyboard/mouse input in the last **30 s** (the same guard as the display lock;
  a veto keeps the count, unreadable idle time does not block). Nearby, unknown/stale or a
  polling gap over 30 s resets the count. The counter lives in private `led-away.json`
  (`{"checks", "last"}`; corrupt resets to zero, which only delays power-off). Unknown/stale
  leaves the strip unchanged.
- Only power is changed; colour and brightness are not set by this automation.
- A successful transition is not repeated on unchanged presence or watcher restart.
  Manual overrides persist until the next presence transition.
- The same 15-second freshness limit is rechecked by the security CLI after device
  authentication, immediately before writing. An expired sample sends nothing.
- Model checks, zero protocol retries and readback use security `light-set`.
  A durable pending marker is saved before dispatch. Timeouts, crashes, malformed
  replies and other unverified results block future strip writes until owner review;
  they do not block the other controllers. No automatic uncertainty acknowledgement.
- A confirmed CLI `device_busy` rejection (exit 2, `result: error`,
  `stage: preflight`, only the expected diagnostic/metadata fields) means the
  invocation never acquired its device lock and sent no power command. Only that
  known no-write result releases its own pending reservation. The watcher waits at
  least **60 seconds** before a new attempt, uses a fresh presence sample/deadline,
  and never retries inside the CLI. The cooldown survives restart and presence flips.
  An already-matching last verified mode needs no command; manual overrides still
  persist. Ambiguous busy replies and all existing uncertain pending markers remain
  blocked for owner review. A busy fault is distinct from an uncertain-command fault.
- Private runtime files: `led-config.json` (`{"enabled": true}` opt-in; default off),
  `led-state.json` version 2 (last verified mode/pending and `last_busy` cooldown;
  version 1 migration preserves pending/mode), `led-alerts.json` (fault latch).
  All are under the existing runtime directory and cycle lock. Existing minute
  notifications now include LED faults, with the same 60-second delay.
- Disable by saving `{"enabled": false}` to `led-config.json` under `cycle.lock`;
  disabling leaves physical power unchanged. Do not delete a pending marker as
  automatic recovery. Re-enable retains transition and uncertainty state.

Busy-lock regression coverage includes strict rejection classification, full-minute
cooldown across restarts/flips, fresh presence after cooldown, safe schema migration,
alert recovery, and persistent blocking after any later uncertain command. All tests
use temporary state and mocked device commands.

2026-10-17 activation: **225 offline keyboard/watcher tests pass under the installed
Python 3.13 runtime, including 24 LED tests**. With explicit owner approval, the
existing watcher was stopped through the scheduler lifecycle, private source/state
backups retained, and only the reviewed preflight-busy pending marker cleared under
both watcher/cycle locks. All other controller state was preserved; no lock file was
deleted and no unrelated pending marker was acknowledged. Re-enabling the same job
loaded the fix. The watcher verified an on transition with no pending/fault; an
independent security status read reported power on. This is device readback, not
physical visual confirmation. Only power was requested; no colour/brightness/effect
setter, new service, scanner, or schedule change was used.

Validation: 161 keyboard/watcher tests, 146 security CLI tests, and 27 chat-tool
tests passed at the initial LED deployment. The initial unverified command correctly latched; recovery
required explicit owner approval. After the runtime fix below, the watcher verified
power on and the owner confirmed live automation worked. No colour/brightness
writes, new BLE scanner, scheduler job, service, or presence policy were introduced.

### macOS background networking and diagnostics

The initial Python 3.14 LaunchAgent could not read the strip even though interactive
control worked. Unified logs confirmed a Local Network privacy block for the
watcher. Registering its Python app and toggling permission did not resolve that
installation's denial; the successful Python 3.13 runtime choice is described below.

Owner action: allow the responsible Python application in **System Settings →
Privacy & Security → Local Network**, then repeat a status-only probe from the
watcher. If no identifiable Python entry is available, use Apple's supported
responsible-app/bundle registration guidance; do not disable privacy controls,
modify the permission database, or move this watcher to root to evade the gate.
Apple reference: [TN3179, macOS considerations](https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy).
Terminal and LaunchAgent permission behavior differs, so an interactive success
alone is insufficient. Permission changes do not clear the LED latch. Fresh
explicit owner approval is still required before any recovery/write attempt.

Diagnostic support (all under the existing `cycle.lock`): saving JSON `true` to
`led-probe-request.json` explicitly requests one status-only probe. It is consumed
before dispatch, never retried automatically, and leaves `led-state.json` intact.
`led-probe-result.json` retains only time, duration, exit code and allowlisted
reason/stage/result labels. `led-failure.json` similarly retains sanitized future
command errors without clearing pending. No raw stderr, credentials or device
responses are persisted. Diagnostics are inactive unless explicitly requested.
161 offline keyboard/watcher tests pass, including read-only probe consumption,
secret exclusion, timeout behavior and durable failure/no-retry coverage.

### Simplified runtime: successful watcher read

The watcher now uses the security project's already-installed Python 3.13 runtime,
which the owner had allowed in Local Network settings. All 161 keyboard/watcher
tests pass under that interpreter. The installed watcher's first `ProgramArguments`
entry is the absolute path to `projects/operation-jarvis/security/.venv-313/bin/python`.
The experimental Python 3.14 `AssociatedBundleIdentifiers` entry was removed.
No new app, service, root execution, permission changes, or network proxy was needed.

After a controlled reload, the status-only probe succeeded. Subsequent explicit
owner-approved recovery produced a verified on transition and cleared LED alerts;
independent security status confirmed power on. The owner confirmed live success.
Credentials, device inventories and detailed runtime diagnostics remain private.

This is the current installed runtime override; `install_watch.py` still defaults
to the keyboard `.venv` for a new installation and refuses an existing service.
Preserve the Python 3.13 override when reinstalling this installation. Do not
replace or remove the security virtualenv while this watcher depends on it.

## Optional Mac lock and dual-display sleep

`display_cycle.py` extends the same watcher/shared basement snapshot; the cron job
remains an alert relay. Disabled by default on new installations; **enabled on this
Mac after owner-confirmed security setup and successful departure/return testing.**
Existing keyboard/mouse effects are unchanged.

Before enabling, the owner must set a macOS login password, disable automatic
login, require the password immediately after display sleep/screensaver, and set
an ordinary inactivity lock timeout. Test Control–Command–Q manually and confirm
a password is actually required. No credentials are collected or stored by JARVIS.
The Mac currently has computer sleep and display sleep set to never; this change
does not modify those system settings. Keep computer sleep off for JARVIS, but set
a normal display/inactivity timeout in System Settings as a fallback.

- Six consecutive fresh basement away watcher checks (normally about 3 seconds
  apart, roughly 15 seconds from first to sixth; owner-changed from three on 2026-12-01
  after false away readings locked the Mac while seated; constant `AWAY_CHECKS` in `display_cycle.py`): request session lock, verify
  `CGSSessionScreenIsLocked`, then `pmset displaysleepnow` for connected displays.
- **Input-activity guard (owner-requested 2026-12-01):** the lock is vetoed while any real
  keyboard/mouse/trackpad input occurred in the last **30 seconds**
  (`CGEventSourceSecondsSinceLastEventType`, `INPUT_GUARD_SECONDS` in `display_cycle.py`). A
  veto keeps the six-check count; the lock proceeds on a later pass once input has been idle
  30 s and presence is still away. A nearby reading clears the count as before. If idle time
  is unreadable, the guard does not block the lock.
- Fresh nearby after successful automated away: declare user activity via IOKit
  once to wake displays. Never unlock, type credentials, or prevent later idle sleep.
- Initial nearby does not wake displays; unchanged states and restarts do not replay
  successful actions. Unknown/stale never triggers an action. The existing backend
  nearby hold and watcher polling latency remain; this is not instantaneous physical
  departure detection. Nearby, unknown/stale, clock reversal, or a polling gap over
  30 seconds resets away confirmation. Old persisted state migrates with its confirmation
  count reset; repeated timestamps and post-save freshness checks do not count.
- Persist a pending marker before actions; any failed/uncertain command blocks all
  subsequent display actions until explicit owner review. No automatic retry.
- The helper is bounded to eight seconds. The macOS lock API is private and may
  change on OS updates; absence/failure blocks display sleep rather than claiming a
  lock. The owner confirmed the original two-minute departure/return behavior worked;
  the six-check safeguard still needs a physical timing check.
- Runtime files: `display-config.json` (opt-in), `display-state.json` (version 2:
  transitions, timer, pending/fault, and `completed_at`). Messages use the existing
  minute-based alert outbox. `completed_at` is persisted only after a successful
  lock/sleep or wake helper result, together with clearing pending. Migration from
  version 1 preserves all uncertainty state and sets this marker to null; initial
  nearby does not manufacture a completed wake.
- The security Android monitor (v1.9) now follows this completed display mode through
  its existing read-only relay. Fresh matching basement presence, a held watcher
  singleton, enabled display config, a fresh heartbeat/check and no pending/fault
  are all required. The relay reads under a nonblocking shared `cycle.lock` and
  never changes controller state. The phone has no separate away timer; it normally
  follows completion within about one second plus request/dispatch time. Disabling
  Computer presence stops the watcher and makes phone replies unknown/unchanged.
  Offline/stale phones are not guaranteed simultaneous; physical acceptance is separate.

After manual security setup, enable under the shared watcher lock:

```sh
cd /Users/dylanrapanan/JARVIS/projects/operation-jarvis/keyboard
.venv/bin/python display_setup.py --enable --confirm-password-and-immediate-lock
```

The watcher must be restarted once to load the new code (use the lifecycle steps
below, wait for exit before bootstrap). Subsequent config changes are read each poll.
To disable only this extension without waking/unlocking/changing lighting:

```sh
.venv/bin/python display_setup.py --disable
```

Re-enabling with existing noninitial state deliberately requires owner review; do
not delete pending state to recover automatically. Backend proximity is not an
authentication factor; a phone/watch left downstairs may keep reporting nearby.
The independent macOS inactivity lock remains necessary.

Validation: 126 offline tests pass (including 13 display tests). Owner confirmed
live lock/sleep/wake worked before removal of the extra two-minute delay; the
subsequent six-check safeguard has offline coverage but awaits physical validation.

## Safety and failures

The keyboard uses the existing signed Karabiner owned-handle bridge: one validated 65-byte output report and exact model/interface checks. The mouse uses its installed signed bridge with one validated feature exchange per command. No new driver, daemon, input capture, firmware operation, USB cutoff or automatic recovery write.

- Persist a pending marker before every command. A timeout, short/unrecognized result or crash after reservation blocks later writes until explicit owner acknowledgment. Restarts and state migrations never clear this block.
- Known pre-write failures may be attempted again only after at least **60 seconds**, even if presence flips. Never retry them at the three-second polling rate.
- No unconditional startup write. Startup requires fresh presence, valid state/preferences and all write gates. A persisted successful away profile is not replayed on startup.
- A singleton `watcher.lock`, shared `cycle.lock`, and the keyboard CLI's `.lighting.lock` prevent duplicate watchers, overlapping passes and multiple keyboard commands. Different device controllers intentionally overlap within one locked pass.
- The owner authorized responsive transitions; these add writes beyond normal once-per-minute rotation. Firmware persistence/storage wear remains unknown. Flapping presence can therefore increase wear risk; no zero-risk claim is made.

## Notifications

Healthy checks and successful ordinary transitions are silent. Controller safety fault latches and pauses still take effect immediately. The relay sends one error only when the same controller's failure remains unresolved for at least **60 seconds**. Recovery before notification is silent: no error, informational blip, or recovery message. Continuing failure is silent after its first error; later confirmed recovery emits one recovery only if that failure was previously notified. A keyboard fault requires a successful lighting command to recover, not just healthy presence.

The watcher timestamps transitions privately; the minute-based alert relay persists independent pending/notified state per controller and delivers only due notifications to the existing bounded JARVIS job history. Typical notification latency is about 1–2 minutes from failure onset. A stale/missing watcher heartbeat follows the same 60-second rule after its 30-second health deadline; watcher recovery is explicitly not device readback. Restarting a relay or watcher does not reset persisted notification timers or replay already-sent errors.

The private alert queue retains at most 64 messages. An extreme prolonged relay outage can discard oldest messages; the relay reconciles controller fault latches when the watcher is responding, preventing stale pending errors after recovery and detecting ongoing failures even if their queued events were lost. Queue/latch persistence is not an exactly-once transaction across process crashes and scheduler delivery. Runtime storage failures use an independent owner-only temporary-directory notification latch and the same delay/recovery rules. If both storage locations are inaccessible, durable delay/deduplication is impossible and a last-resort storage error remains immediate.

## Files and controls

Project: `/Users/dylanrapanan/JARVIS/projects/operation-jarvis/keyboard`.

Runtime: `~/Library/Application Support/JARVIS/ajazz-keyboard/`, owner-only directory/files:

- `state.json` version 4: timestamps, counters, last effect, `away_applied`, pending marker and mode. Versions 1–3 migrate without clearing pending. Previously applied black/purple is not treated as already-applied white ripples.
- `mouse-state.json` version 1: last tick/attempt, last acknowledged `steady`/`off`, succeeded and pending markers. `mouse-alerts.json` stores a separate fault latch. The mouse daemon journal also survives restarts.
- `alerts.json`: persistent device/presence/preferences/state fault latch.
- `watcher.json`: heartbeat and bounded timestamped alert outbox (legacy untimestamped events remain readable and begin their 60-second grace at first relay); `watcher-health.json`: relay health latch.
- `notifications.json` version 1: per-controller failure start, sanitized message, and whether its error was notified. Independent runtime-storage notifications use `${TMPDIR}/jarvis-computer-presence-notifications-<uid>/notifications.json`, with an owner-only directory/files.
- `last-command-error.json`: latest sanitized error class, never raw child stderr. May be historical after recovery.
- `watcher.log`: bounded 64 KiB log with one backup for watcher storage failures.
- `diagnostics.json`: last 32 sanitized timestamped presence/controller/start events, including snapshot age and listener reason when available. No raw backend responses or device identifiers.
- `error-history.json`: last 32 keyboard-controller failures, including transport/validation deadlines and sanitized keyboard rejection reasons. `last-command-error.json` remains the latest keyboard command failure only.
- `watcher-started.json`: watcher start time. The relay defers notifications for the first 30 seconds, preserving its queue and health latch; device safety checks and polling are unchanged. The 60-second unresolved-failure threshold still applies after startup grace.
- Short-lived failures remain in private diagnostics only. A due, unresolved error fails that scheduler report; suppressed checks and already-recovered interruptions remain completely silent. This does not imply device-state verification.
- `black-colour-test.json`: historical authorized black trial, visual/typing confirmation and normal-lighting restoration. Not current away configuration.

LaunchAgent plist: `~/Library/LaunchAgents/com.jarvis.ajazz-keyboard-watch.plist`.

```sh
cd /Users/dylanrapanan/JARVIS/projects/operation-jarvis/keyboard
.venv/bin/python cycle.py --status  # local cached state, not device readback
.venv/bin/python mouse_cycle.py --status
./ajazz status                     # connection metadata only
launchctl print gui/$(id -u)/com.jarvis.ajazz-keyboard-watch
```

To stop all Computer presence actions, **disable the Computer presence scheduler
job** (`job_2cce9751d483`). The backend now disables and unloads the watcher as part
of that operation and verifies process exit. Even an already-disabled job reconciles
the watcher to stopped. Removing this exact job also stops its watcher first.

Lifecycle changes are serialized, never replace the installed plist/runtime,
never wake/unlock or change physical outputs, and never clear pending/fault state.
A failed/uncertain lifecycle operation leaves the schedule disabled and reports
that controller state is not verified; there is no automatic replay. Read-only
job inventory/status and unrelated jobs do not control the watcher.

For explicit maintenance only, unload the watcher independently:

```sh
launchctl bootout gui/$(id -u)/com.jarvis.ajazz-keyboard-watch
```

Prefer enabling the Computer presence job to restore both halves. Enabling can
resume device actions; it does not acknowledge any uncertain controller action.
Lifecycle changes do not implicitly enable either half; use the explicit job enable/disable operation and verify its result.

For an independent maintenance restart only, first inspect/clear the intentional
launchd disable flag with owner authorization, then bootstrap only when intended:

```sh
launchctl bootstrap gui/$(id -u) "$HOME/Library/LaunchAgents/com.jarvis.ajazz-keyboard-watch.plist"
```

Do not immediately bootstrap while bootout is still completing. Do not use privileged/root recovery or automatically retry failed lifecycle operations. `install_watch.py --install` is first-install only and refuses an existing service/plist. The watcher runs in the logged-in user's launchd domain, not as a system/root service.

`cycle.py --once` retains the legacy bounded/two-check behavior for explicit manual use; it is no longer scheduled. Do not manually run it alongside the watcher. `cycle.py --acknowledge-uncertain` remains an explicit owner-only recovery decision: it sends nothing, clears the pending block and resets the away latch; a later fresh watcher check may then send a command. Never invoke acknowledgment automatically. Mouse recovery uses `.venv/bin/python mouse_cycle.py --acknowledge-uncertain`, which coordinates the daemon and local marker, sends no device report, and requires fresh presence after a full-minute cooldown. Do not use only the manual CLI's daemon acknowledgement to clear an automation fault.

## Validation

147 offline tests pass, including the keyboard/bridge suite, mouse transitions, shared-snapshot freshness, never-breathing allowlist, restart suppression, independent faults, state migration, uncertainty, and persistent-failure notification tests (60-second boundary, silent blips, conditional recovery, legacy queue events, queue/latch reconciliation, and independent storage fallback). Tests use mocks and send no device reports.

Live deployment: keyboard switched to white immediately, mouse acknowledged steady mode, and the restarted watcher reports keyboard cycling plus mouse steady, no faults and no pending writes. Mouse steady/off follows fresh backend basement state; physical departure/return acceptance remains pending.

During activation the watcher encountered a known pre-write failure, then successfully applied the requested away profile on a later permitted check. The successful request is recorded as `mode: away`, `away_applied: true`, `pending: false`, with no faults. This confirms transport acceptance, not visual output or firmware persistence. The underlying raw cause of the initial transient failure was not retained; sanitized diagnostics are now retained for future failures.
