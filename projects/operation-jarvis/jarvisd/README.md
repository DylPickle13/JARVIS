> **Active release (2026-12-12 EST, late):** `20261213T033802Z-pi-rpc-active-count`, copied
> from `20261212T171344Z-pi-update-indicator` with only the `pi.rpcActive` fix:
> `_pi_sessions()` now reads `pi_rpc`'s dict-shaped `sessions` map (the legacy list is
> still accepted) and ignores active entries whose host PID has exited. Previously the
> dict was iterated by key, so `rpcActive` was always 0. Room-audio Pi RPC status now
> lands in `.pi/runtime/pi-rpc-sessions.json` because the shared client moved to
> [`jarvis_shared/`](../jarvis_shared/). Release verify 923 OK; repo verify 1070 OK;
> deploy gap 0.49 s, readiness 200, protected state unchanged; a live injected status
> entry was counted, then cleared. Rollback: `prior-*.plist` in that release.
>
> **Previous release (2026-12-12 EST):** `20261212T171344Z-pi-update-indicator`, copied
> from `20261206T144012Z-security-read-confirm` with only the Pi release check: a
> noncritical `piUpdate` subsystem (installed `~/.pi/agent/install/current-version` vs
> `https://pi.dev/api/latest-version`, checked hourly, failures retried after 10 min,
> stale after 3 h, check only) and an additive `piVersion` per `pi.mobileSessions` row.
> Consumed by Pi Desk ([indicator](../pi-desk/README.md#pi-update-indicator--2026-12-12)).
> Prior release paths below remain as before.
>
> **Previous release (2026-12-06 EST):** `20261206T144012Z-security-read-confirm`, copied
> from `20261025T210452Z-presence-pause-marker` with only the security poller change
> ([reconnect-gap confirmation](docs/shared-security-reader.md#reconnect-gap-confirmation--deployed-2026-12-06-est)).
> `JARVISD_SECURITY_CLI` and `JARVISD_DEVICE_REGISTRY` still reference the 2026-10-25
> release, which must be retained. Daemon, watchdog and other `source/repository` paths
> moved to the new release; prior plists are saved there as `prior-*.plist`.
>
> **Single active release (2026-10-27 EDT, superseded):** `20261025T210452Z-presence-pause-marker`
> was the only release referenced by the daemon and watchdog plists. On 2026-10-27 the
> owner-requested consolidation (`consolidate.py`, report `consolidation-report.json`
> in that release) moved the daemon WorkingDirectory, `JARVISD_SECURITY_CLI`
> (`security-reader/`, copied unchanged) and the watchdog (`resurrector.sh`,
> byte-identical) off `20261024T125911Z-barn-receipt-settle`, which is now unreferenced
> and retained only as rollback material. Scheduler runner, smart-actions CLI and the
> interpreter intentionally remain live-repo paths. Older release names below are history.
>
> **Deployment checkpoint (2026-09-19):** `20260919T215836Z-room-session10`.
> CLI/Pi device writes use authenticated loopback `/api/v1/local-control`;
> current native clients use `/api/v1/device-command` with existing app auth.
> Legacy `/api/v1/command` device writes return 409. The ownership stack remains
> inactive. See [minimum deployment](docs/simple-deployment.md),
> [native controls](../jarvis-app/docs/native-control-update.md) and
> [Room Audio / Session 10](../jarvis-app/docs/room-session10.md).
> Installed deployment records remain authoritative.

## Device coverage (2026-09-30 EDT)

The existing health/monitor APIs now include scoped per-device coverage and reuse
incident history. Active release `20261001T015215Z-device-coverage`: 26 entries,
26 background checks, including the hardwired doorbell's direct TCP endpoint;
alerts remain off. iPhone USB, Watch and Master Chief are excluded at the owner's request.
The [workflow dependency map](docs/workflow-health-map.md) records the System-only
grouping installed on iPhone and Watch in build 236.
Build 235's Home coverage card was rejected by the owner; the iPhone was restored
to audited build 234, then updated to build 236 with System-only grouping.
Health UI belongs on System, not Home. Backend checks remain active. See [coverage, limitations and rollback](docs/device-coverage.md).

# jarvisd — shared control backend

## Shared Claude cooldown — deployed 2026-10-17 EDT

Active release `20261018T003031Z-claude-shared-cooldown-r2` enforces a shared
**120-second minimum** after each Claude check, including explicit app/Watch
refreshes and foreground wakeups. HTTP 429 triggers **5/10/20/30-minute backoff**,
honoring longer valid Retry-After values up to one day. Success resets backoff.
Codex, idle cadence and freshness behavior are unchanged. The cooldown is
in-memory; direct CLI checks and other apps are outside its budget.

Verified at **20:33 EDT** after **880 backend, 12 quota/auth and 84 SDK tests**.
Only backend/watchdog cycled (0.336 s to liveness); configuration, repaired
registry, history, unrelated services/Pi/Minecraft were preserved. Initial Claude
usage remained rate-limited and entered cooldown; recovery is not claimed.
See [policy, deployment and rollback](../docs/provider-quotas.md#shared-claude-cooldown--deployed-2026-10-17-edt).

## Claude polling interval — deployed 2026-10-17 EDT

Release `20261018T001936Z-claude-two-minute-polling` changes only Claude's
active periodic interval from 60 to **120 seconds**. Idle remains 300 seconds;
Codex, explicit refreshes and freshness limits are unchanged. No rate-limit
backoff was added. Verified at **20:21 EDT** after 868 backend, 9 quota/auth and
84 SDK tests; unrelated services/sessions, repaired registry, authentication and
history were preserved. Claude's first collection was unavailable; the owner
subsequently confirmed the Pi-desk reading returned. Future rate limits remain
possible.
The prior provider-quota release is retained for rollback.

## Codex/Claude quota collectors — deployed 2026-10-17 EDT

Release `20261017T213141Z-provider-quotas` adds independent, noncritical
Claude weekly/five-hour usage beside Codex. Fresh authenticated readback verified
both providers and health components at **17:39 EDT**. The 612-input frozen
installed-baseline candidate passed **867 backend tests, 9 quota/auth tests and
84 SDK safety tests**; unrelated working-tree changes were not deployed.

Only jarvisd and its watchdog were cycled (**0.378 s** to daemon liveness).
The verified October 11 address-repair registry, 27-device inventory, Codex and
monitoring configuration, authentication, unrelated services/Pi/Minecraft,
SQLite history identities, retained event content and ten-second cadence were
preserved. No model probe, physical command or native app reinstall occurred.
Prior source/plists/configuration and consistent history backups remain retained.
See [full rollout, Pi-desk activation and rollback](../docs/provider-quotas.md).

## Picture-frame availability — deployed 2026-10-06 EDT

Release `20261006T193632Z-picture-frame-health` activated at **15:52 EDT** from the
exact installed Home-automations baseline. A single opt-in `frame` entry checks
the approved hardware/build pins and installed Frameo package, reporting fresh
availability or unreachable/unknown evidence with timestamps. The actual backend
launch-context check and later periodic observations passed. Frozen verification
passed **862 backend tests, 11 worker tests and all SDK gates**. Only jarvisd and
its watchdog restarted (0.334 s to liveness); the original 26 registry entries,
unrelated services/Pi, configuration and SQLite history/cadence were preserved.
No controls, photos, new API routes or native app changes. The bounded worker
preserves the shared controller lock and private legacy consent. See
[scope, activation evidence, limitations and rollback](docs/picture-frame-health.md).

## Home automation cards — backend and native build 254 deployed

The closed authenticated Home command route and cached state projection support
Automatic Voice (unsolicited announcements only) and the privately pinned Barn
door Protocol. Voice suppression preserves desk automation and shared sensor
reads. Durable receipts precede mutations; cloud changes are single-flight,
revision-bound, one-shot and readback-verified, never auto-login/retry/execute.
Owner-approved backend `20261006T014750Z-home-automations` and six affected speech
producers are activated: Automatic Voice On, Barn Door Off. Source opt-ins,
sensor/speech safeguards, shared room/Pi identities, configuration and history
are preserved; no cloud mutation or physical output test ran. Frozen installed-
baseline verification passed 846 tests plus all SDK gates. Native 254 was
installed once/version/process verified on both devices at 22:13 EDT, following
two retained pre-install Watch readiness failures and owner reconnection. All
immediate gates passed; no install/write retry or service restart occurred during
the native rollout. Backend health and shared On/Off state verified healthy;
physical acceptance remains owner review. Exact backend and signed-native 253
rollback evidence are retained. See
[native behaviour, private policy activation and guarded rollout](../jarvis-app/docs/home-automations.md).

## Optional Minecraft bot health — deployed 2026-10-05 EDT

Owner-approved `20261005T230631Z-informational-bot` activated at **19:15 EDT**.
Only the bot's explicit optional `healthPolicy: informational` is excluded from
system health; its real process/readiness/error observations remain visible.
825 frozen backend tests and three isolated SDK gates passed. Only jarvisd and
its watchdog were cycled (0.548 s daemon restart); existing configuration/auth,
registry entries, history identity/cadence, unrelated services, Pi panes and
Minecraft identities were preserved. Sensor failures/latch remain unchanged.
Matching native **253** installed once on both devices and independently
version/process verified at **19:21 EDT**, after a read-only Watch preflight
failure and fresh owner-ready continuation. No device write was replayed. All
18 protected services, Pi panes and backend/Minecraft identities were preserved
during native installation; exact signed 252 rollback remains retained.
See [policy, verification and deployment](docs/minecraft-services.md#informational-bot-health-policy--deployed).

## Pi session names — deployed 2026-10-04 EDT

Release `20261004T162812Z-pi-session-names` activated and verified at **12:55 EDT**,
paired with iPhone build **248** installed at **12:58 EDT**. The fixed
`mobileSessions` projection optionally includes actual saved `session_info.name`
metadata from the same fresh PID descriptor's exact file. Names are never inferred
from prompts or tmux IDs. The bounded reader handles rename/clear/resume and rejects
stale/ambiguous identities; lifecycle compatibility and collector cadence are
preserved. Live cached state verifies 7 names and 3 unnamed New sessions, with
no name text logged.

The candidate was prepared from the exact installed history-cadence release,
changing only the name projection, new metadata helper and its focused tests;
**795 frozen shipped-backend tests passed**. Unrelated installed differences and
CLI/vendor/Python runtime were preserved; operational candidate tests separately
passed 891. The documented watchdog-coordinated daemon restart took **0.557 s**.
All 16 unrelated protected service records and existing Pi identities were
preserved. Configuration/credentials, original history-file identity and its
10-second cadence were verified unchanged. Existing API authentication and local
readiness checks passed. Exact prior source/daemon/watchdog plists and a consistent
read-only history backup remain retained. No hardware write, Pi reload/restart or
new route was introduced. See the
[native deployment and privacy/resource limits](../jarvis-app/docs/pi-session-names.md).

**History access correction deployed (2026-09-30 EDT):**
`20260930T041842Z-history-dashboard-access` now applies the same authorization as
cached dashboard state. Trusted-network history needs no token; token mode still
requires the existing API token. No global auth/CIDR/credential changes. Only
jarvisd restarted (0.572s); 735 frozen tests passed, tokenless reads returned 200,
protected services/Pi/configuration and existing database files were preserved.
The original history release remains retained for this correction's rollback.

The stdlib-only Python HTTP backend for Operation JARVIS. The native iPhone,
Watch, and widget clients use its existing API; backend ownership is independent
of those clients. See the [architecture and phased plan](../docs/backend-architecture.md).

## Security light-strip tracking (2026-09-30 EDT)

Deployment `20261001T012512Z-led-backend` adds L930-5 status projection and
`led-strip` to the existing read-only security poller/health tracking. Power,
brightness, colour, effect and transition settings are available through the
existing authenticated security status route. Presence remains power-only;
no effect was changed and no new HTTP write route or service was introduced.
See [light-strip backend tracking](docs/led-strip.md) for boundaries and verification.

## Private scheduler backend

Scheduling, retained job history, APNs delivery/registration, and completion
receipts now belong to [`jarvisd_core/scheduler/`](jarvisd_core/scheduler/).
The launchd worker remains separate from the HTTP process. Runtime state is under
`../data/scheduler/` and `../data/session-notifications/`, not `.pi`. Pi only
provides thin tool/lifecycle extensions; the old scheduler directory and runtime
aliases are removed. See the [scheduler README](jarvisd_core/scheduler/README.md)
for ownership, consumer paths, tests, and safe migration/rollback. The
[installed cutover record](docs/scheduler-relocation.md) documents verification
and remaining `.pi` extraction candidates.

**Job categories deployed 2026-09-25 EDT:** release
`20260926T022259Z-job-categories` adds the sanitized `category` field to the
installed daemon's scheduled-jobs projection for native build 226. The release
preserves the previous frozen backend and all configuration, changing only the
projection and focused tests (690 frozen-backend tests passed). Authenticated
jobs/history, diagnostics, and health reads passed; Shopping, Maintenance, and
Home Automation assignments were verified. Only jarvisd was restarted; scheduler,
watchdog, terminal/audio services, and Pi pane identities were preserved. The
initial launchd registration race was rolled back before an unload-aware retry
succeeded. Physical UI acceptance remains separate from API verification.

**Exclusive-ownership cutover is not active:** see the historical
[candidate progress and blocking gates](docs/cutover-status.md). The deployed
best-effort CLI/Pi and native routing does not require that deferred machinery.

## oMLX update indicator (deployed 2026-09-20)

**Fast polling correction deployed 2026-09-30:**
`20260930T164539Z-omlx-fast-update` changes only the installed backend's update
cadence/freshness policy. All 750 frozen-backend tests and four native indicator
tests passed; live local update timestamps advanced every ~2 seconds. Existing
native freshness gates need no app reinstall. Only jarvisd and its watchdog were
cycled; oMLX and protected terminal/audio processes were unchanged.

**Authenticated LAN access restored 2026-09-30:**
`20260930T165244Z-omlx-auth` adds opt-in renewable admin sessions. oMLX 0.7.0
had migrated unauthenticated LAN bindings to `127.0.0.1`; both servers now use
separate random API keys, mandatory authentication (including inference), and
their original `0.0.0.0:8000` binding. Both dashboard rows were verified fresh,
both update results unavailable/false, authenticated generation returned OK on
both Macs, and unauthenticated model/admin requests were rejected with HTTP 401.
All 756 frozen-backend tests passed. Pi's private `.env` and model-provider
credentials were updated; existing Pi sessions need `/reload`. No iPhone
reinstall is required. HTTP remains private-LAN-only, not public/TLS service.

Deployment record: `20260920T230414Z-omlx-update-indicator`. Read-only health and
both server checks passed; protected terminal/audio services and pane identities
were unchanged. Only the backend daemon was replaced; oMLX was not restarted.

`GET /api/v1/omlx` includes optional per-server `update` metadata. Independent,
single-flight workers read each configured oMLX server's `/admin/api/update-check`
every **2 seconds with an active dashboard lease**, or **60 seconds idle**, using
that server's installed-version comparison and selected release channel. An
idle-to-active transition wakes the checks immediately without blocking the read.
oMLX owns its hourly GitHub cache; jarvisd does not force upstream release checks.
Only availability, a validated release version, and cache health/age are exposed;
no release URLs, credentials, downloads, installs, or service restarts.
Update samples expire after **6 seconds**, and failed checks mark retained data
stale immediately. The existing iPhone/Watch title dot already requires non-stale
update metadata AND activity fresh within six seconds (including elapsed client
time), so this backend correction needs no native app replacement. The legacy
native two-hour update-age ceiling is not the effective freshness policy against
this backend. Missing/unsupported checks show no dot. A slow update check never
blocks activity or the other server; its existing seven-second timeout remains.

### oMLX authentication

Configure `JARVISD_OMLX_64_API_KEY_FILE` and `JARVISD_OMLX_16_API_KEY_FILE` with
owner-only regular files (0600) containing each server's primary API key. The
installed files live under `~/Library/Application Support/JARVIS/omlx-auth/`
(0700). Never commit keys or put their values in command arguments or logs.
`jarvisd_core/omlx_auth.py` logs in only at the fixed private server's
`POST /admin/api/login`; ordinary activity/update requests remain GET-only.
Cookies stay in memory, renew after 12 hours (before the 24-hour server expiry),
and are invalidated on 401/403 for a later poll to reauthenticate. Login is
single-flight per host/file, with a 30-second attempt cooldown, bounded response,
three-second connect timeout and three-second post-connect deadline. It never
follows redirects or changes oMLX settings/models. Failures expose only generic
status, never credentials. Legacy `JARVISD_OMLX_*_COOKIE_FILE` remains supported;
configuring both auth sources for a host fails closed.

## Whole-Mac RAM telemetry

Deployed 2026-09-20 EDT: `20260921T023147Z-host-memory`, alongside native build
206. Both hosts returned fresh whole-Mac readings through the installed daemon.
Health checks passed and protected terminal/audio service and pane identities
were unchanged. Only jarvisd was replaced; neither oMLX server was restarted.

`GET /api/v1/omlx` adds optional per-server `hostMemory`: `ok`, `usedBytes`,
`totalBytes`, `definition`, `ageSeconds`, and `stale` (a sanitized `error` on cold
failure). This is backend-owned host telemetry, never oMLX process/model memory.
`jarvisd_core/host_memory.py` reads `sysctl hw.memsize` and `vm_stat` locally for
`mac-mini-64`, and through the existing trusted SSH alias `mac-mini-16` for that
host. The daemon account must already have noninteractive SSH access and a known
host key; the collector never provisions credentials or accepts new keys.

Independent single-flight workers sample every 10 seconds while the oMLX card is
visible and every 60 seconds while idle after the first request. Reads have a
four-second deadline, a 16 KiB output cap, no login prompts, and no retries.
A 30-second freshness limit and immediate failure invalidation apply independently
of oMLX activity/release checks. API polls only read cached snapshots; they do not
wait for SSH, and client code never collects host metrics itself.

Memory used is `(anonymous - purgeable + wired + physical compressor) * pageSize`.
This follows macOS's app/wired/compressed categories, excludes reclaimable
file-backed cache, and does not double-count logical compressed pages or swap.
It is not `total - free` or `total - available`; independent samples can differ
from Activity Monitor's live display. The wire definition is
`macos-nonpurgeable-anonymous-wired-compressed`. Missing/inconsistent counters
fail closed. The static card shows rounded GiB as `38G`; VoiceOver gives one
decimal and total capacity. Old backends and stale host reads show `—`, with no
fallback to the existing oMLX-only `memoryUsedBytes` field.

## Basement presence

`GET /api/v1/presence` exposes sanitized, read-only basement proximity from the
local Mac BLE listener. Requires API-token or authenticated loopback access;
not included in trusted-network aggregate state. Missing/stale data is unknown.
`zones` contains only the basement zone, alongside the legacy basement `presence`
field. The Raspberry Pi living-room zone (added 2026-09-21) was retired on
2026-10-20. See [presence](../presence/README.md).

## On-demand network speed diagnostic (source-only)

`GET /api/v1/network/speed-test` returns an in-memory snapshot without starting
work. `POST` to the same route with `{"acknowledgeBandwidth": true}` starts an
asynchronous local `/usr/bin/networkQuality -c -M 60` test. Both require the API
token or authenticated loopback local-control credentials, even in trusted-network
mode. Unapproved origins, query parameters, extra fields and remote selectors
are rejected. Clients must show the returned bandwidth warning before requesting
acknowledgement: tests consume substantial data and can disrupt streaming.

POST returns 202 when admitted, 409 while running, or 429 with `Retry-After`
during the five-minute start-to-start cooldown (including failed runs). GET
reports `idle`, `running`, `completed`, or `failed`, a test ID, Unix-second start/
finish timestamps, sanitized error, and `result` containing `downloadMbps`,
`uploadMbps`, and `idleLatencyMs`. Throughput is simultaneous upload/download,
not an Ookla-equivalent sequential benchmark. `ok` describes the API response;
inspect `status` for test success. Results are historical snapshots, never live
connectivity indicators; they and the cooldown reset when jarvisd restarts.

Only Home internet — mac-mini-64 is measured, not phone Wi-Fi/cellular. One
background worker has a 75-second hard deadline, 64 KiB output cap, fixed argv,
normal TLS validation, and no retries. No automatic polling tests, schedules,
new dependencies, raw provider metadata, or native-client changes. Parsing uses
this Mac's documented networkQuality JSON fields; live provider validation and
deployment remain pending. No daemon restart or actual bandwidth test was
performed during implementation.

## Efficiency release (deployed 2026-09-22 EDT)

Efficiency baseline: `20260922T152918Z-efficiency-audit` (still the watchdog
release). Backend `20260922T162806Z-periodic-service-health` preserves this baseline
and adds the service-health metadata described below.
See [implementation and deployment verification](../docs/efficiency-audit.md).
This adds bounded Unix HTTP reads, expiry for all monitored integration caches,
watchdog failure hysteresis, single-worker bulk plug reads, token-protected
`GET /api/v1/diagnostics`, and `GET /api/v1/state?mode=cached` without collection
leases. The frozen source passed 972 Python tests. All four configured plugs and
nine monitoring entries were available in the live sample; radio freshness and
physical transitions remain unverified. Only jarvisd/watchdog were restarted;
notifications remain off. The previously committed, explicit-only network-speed
endpoint is included; no speed test ran. Voice retry/client polling changes are
source-only pending separate voice/app rollout. No SDK dependency was upgraded.
New offline verification and release preparation tools live in `../scripts/`.

## Native monitoring (deployed 2026-09-22 EDT)

The source now also supports an independent Claude quota collector. This is not
part of the historical deployments below; see [provider quota integration](../docs/provider-quotas.md).

Baseline release `20260922T143035Z-passive-monitoring` added separate **on-demand**
read health for purifier, presence and Pi/Mac room audio. No extra device polling,
cloud authentication or recovery attempts; no incidents for expired passive data.
653 frozen-backend tests passed. Live sensor reads showed intermittent failures;
monitoring availability is not a claim of proven sensor reliability.

Release `20260922T142353Z-expanded-monitoring` also monitors existing Pi,
services, network and Codex quota caches. All nine configured read-health checks
were available after activation; 650 frozen-backend tests passed. Notifications
remain disabled and no dashboard is served. Physical sensor transition and real
hub outage tests were skipped at the owner's request, not marked passed.

Deployment `20260922T135534Z-native-monitoring` enables 60-second, completion-relative
polling for `door-sensor` and `motion-sensor`, with **notifications disabled**.
The frozen release passed 650 backend tests; both sensors completed two background
checks with available hub snapshots. Plug and both oMLX read-health checks passed.
Protected terminal/audio service identities were unchanged. The unrelated
network-speed work was excluded. The browser dashboard has been removed at the
owner's request in release `20260922T141423Z-remove-monitor-dashboard`;
monitoring remains available through authenticated APIs. Both removed dashboard
URLs return 404, 650 frozen-backend tests passed, and sensor polling resumed.
Physical transitions and radio freshness are not established by these checks.

The local implementation adds serialized security polling, bounded sensor-read
recovery, and authenticated cache-only `/api/v1/monitor/*` endpoints. It extends
the existing daemon with bounded SQLite incident history, sustained-failure and
recovery detection, and optional local Mac notifications. No browser dashboard,
Kuma, VM, container or separate daemon. Monitoring and
notifications default off in source; the installed activation above enables only
polling/monitoring, not notifications.
See [configuration and acceptance checks](docs/monitoring-native.md).
Purifier recovery protections remain unchanged.

## Sensor-inclusive backend health (deployed 2026-09-30 EDT)

Release `20260930T153603Z-sensor-health` includes existing configured sensor-read
availability in backend current health and future `devices`/`overall` history.
State and `/api/v1/health` add `health.components.security`; failed reads are
unavailable and expired/missing observations unknown. No additional device polls,
alerts, sensor-state exposure or native-app rebuild. `/health` remains liveness.
747 frozen backend tests, 149 reader tests, and live cached-health/history checks
passed. See [deployment details](docs/monitoring-native.md).

## System health chart history (deployed 2026-09-29 EDT)

Release **`20260930T010227Z-system-history`** enables the optional
[System history backend](docs/system-history.md). Recording began at **21:08:02
EDT on 2026-09-29**, with no invented earlier coverage. The isolated installed
candidate passed **732 backend tests** using the runtime interpreter; the broader
working-tree implementation passed 789. Authenticated `1h`/`24h`/`7d` reads,
component drill-down, auth/query rejection, private storage and ordinary recording
growth passed live read-only verification. All 158 prior incident records remained.
Only jarvisd was restarted (0.426 seconds); watchdog, scheduler, terminal/audio,
10 Pi process identities and native apps were unchanged. Verification evidence
is retained in the private deployment directory. At the owner's request, the
just-completed backend rollback folder and unreferenced prior job-categories
release were removed at 21:23 EDT; active dependencies, production databases and
all unrelated app artifacts were retained.

Release **`20261001T032215Z-history-cadence`** decouples chart recording from the
incident cycle: cached health is recorded every **10 seconds** by an in-process
history worker. Device polling, 30-second plug freshness, 60-second incident
monitoring and one-minute chart buckets are unchanged. Earlier gaps are not
backfilled. The frozen candidate passed **781 backend tests**. Seven-day simulated
storage used 79 MiB with a 192 MiB database cap; see the history document for limits.

Cached-health evaluations use separate bounded SQLite storage. Explicit freshness/recording gaps and worst-state-preserving
aggregation remain mandatory: unavailable observations are not proven physical
outages. A bounded history-read burst incremented no collector, adapter, security
or oMLX work counters; concurrent clients were not excluded from the longer
sample. No extra device polling, foreground leases, commands or alerts were added.
`JARVISD_SYSTEM_HISTORY_ENABLED` still defaults to `false` in source; the installed
plist explicitly enables it. Native history UI has not been implemented/deployed.

## Current responsibilities

- Cached state with per-subsystem freshness and last-good observations.
- Validated plug/purifier commands through existing adapters, with per-device
  daemon write admission, freshness rechecks, and uncertain-result cache barriers.
- Private workers for all command actions, including local system status; no
  public-CLI dependency. Writes carry admitted host/CID checks into vendor wrappers.
- Read-only telemetry, scheduler projections, and sanitized event ingestion.
- Allowlisted service operations, room-audio status/exact-turn stop, and the
  existing native signing helper integration.

Security integration, general Raspberry Pi management, exclusive client ownership,
and new permission scopes are future phases. The deployed routes add no device
capabilities. Conflicting, unknown-device, or stale-cache writes are now rejected
before dispatch; see [integration contracts](docs/integration-contracts.md). `terminald`, room audio, and the scheduler remain
separate services. The daemon is not a shell or replacement agent runtime.

## Historical exclusive-ownership candidate notes

The following notes describe earlier milestones, not current deployment status.
In particular, the foundation rollout below was superseded by the minimum
CLI/Pi rollout and native-client/room-audio updates linked above.

The [client convergence contract](docs/client-convergence.md) now defines no
outage fallback/replay, explicit drained maintenance, and cohort ownership epochs.
Its tested reference model is not wired into any writer: the current deployment
remains mixed-legacy, without a cross-client maintenance fence or intent journal.
The [persistent ledger foundation](docs/control-ledger.md) now implements closed
startup, durable duplicate rejection and uncertainty/read fences in isolation;
production protocol, legacy fencing, client transport and retention gates remain.
A [dormant candidate v2 boundary](docs/control-protocol.md) now connects strict
non-v1 command envelopes to the ledger with synthetic hosts only. It adds no live
route. The [dormant device host](docs/device-host.md) now connects it to the real
dispatcher/coordinator with fake-runner tests and activated-epoch read fences.
Runtime composition, authentication, legacy fencing and client certification remain.
A new **source-only** [local-client identity/transport candidate](docs/local-control-client.md)
adds scoped enrollment, signed requests/replies and a one-submission loopback client.
It has not been deployed. The [connection candidate](docs/control-connection.md)
now supplies an explicit `control-cli.py` entry, private credential bundles, bounded
raw HTTP framing and an opt-in server that retires v1 device writes. Actual parser/
handler/dispatcher tests use fake hardware. Normal startup and default CLI/Pi routing
remain unchanged; persistent/vendor fences, production composition and cutover remain.

The [compatible foundation rollout](docs/foundation-rollout.md) bundles these
components and explicit readback reconciliation **without activating v2 ownership**.
Deployment `20260919T155241Z-control-foundations` was activated at that milestone
and read-only verification passed. Installed plists/deployment records identify the running
package; bundled code is not a completed client cutover. Existing v1/direct-client
behavior remains intact.

## Layout and configuration

- `jarvisd.py`: composition root and legacy API/non-device collector/service wiring.
- `device-worker.py`: private allowlisted worker entry, never the public CLI.
- `jarvisd_core/`: config, auth, commands, HTTP input, events, logging, diagnostics,
  state coordination, device adapters/collectors, and bounded write admission/dispatch;
  no import-time I/O.
- `docs/integration-contracts.md`: implemented boundaries and next extraction gates.
- `docs/device-adapters.md`: private worker path, legacy parity, and retry-review limits.
- `docs/client-convergence.md`: outage/maintenance/ownership policy and cutover gates;
  `jarvisd_core/client_policy.py` is an offline reference, **not live enforcement**.
- `docs/control-ledger.md`: dormant persistent ownership/reservation primitives in
  `jarvisd_core/control_ledger.py`; explicit private storage, no runtime wiring.
- `docs/control-protocol.md`: strict candidate protocol/receipt boundary in
  `jarvisd_core/control_protocol.py`, portable digest fixtures and remaining gates.
- `docs/device-host.md`: dormant protocol-to-dispatcher bridge, immutable catalogue,
  activated-epoch observations and authorization/identity rechecks.
- `docs/local-control-client.md`: source-only CLI-first identity/transport candidate,
  synthetic-peer evidence, inventory limits and remaining cutover gates.
- `docs/control-connection.md`: explicit candidate CLI, private bundles, real HTTP
  boundary, process-local v1 fence, compatibility limits and uncompleted live cutover.
- `docs/foundation-rollout.md`: compatible deployment/rollback scope, inactive
  ownership gates and explicit readback reconciliation.
- `tests/`: SDK-free API, infrastructure, vendor-wrapper, policy, and relocation tests.
- `tests_sdk/`: real Kasa/VeSync SDK tests against synthetic loopback peers only.
- `services.json`: existing service allowlist.
- `launchd/`: host-specific LaunchAgent templates; review paths before use.
- `resurrector.sh`: separate daemon health watchdog.
- `logs/`: ignored private logs/event history; never commit.

Port **8790** and labels `com.operation-jarvis.jarvisd` and
`com.operation-jarvis.jarvisd-resurrector` are unchanged. Authentication remains
explicit trusted-network or token mode; never expose the daemon publicly.
See the [native trust boundaries](../jarvis-app/docs/architecture.md#security-and-trust-boundaries).

Source-relative defaults now find `services.json` and `logs/` here. The signing
helper stays at `../jarvis-app/scripts/renew-free-signing.sh`, resolved through
`OPERATION_ROOT`, not the daemon's parent app directory. Existing environment
overrides remain supported. In a frozen artifact deployment explicitly configure
`JARVISD_OPERATION_ROOT`, `JARVISD_PROJECT_ROOT`, and private services/event/log
paths; preserve all existing authentication and runtime overrides.

## Read-only Minecraft services (deployed 2026-10-04 EDT)

The service registry now supports optional continuous **Minecraft Server** and
**Minecraft JARVIS Bot** rows alongside existing LaunchAgents. A fixed local
adapter verifies project cwd, private executable and process ownership; bounded
listener/loopback health checks distinguish process running from readiness.
No Minecraft control permission, startup or process-manager change is added.
The iPhone/Watch Home Services indicator opens a read-only generic service list.
See [contract, verification and separate deployment gates](docs/minecraft-services.md).
Backend `20261005T032800Z-minecraft-services` activated at 23:55 EDT after 820
frozen tests and three SDK gates. Signed native build **250** was independently
installed/version/process verified on both devices at 23:56 EDT. Paper remained
running with its verified Java listener; the bot remained stopped. Only jarvisd
and its watchdog were cycled; credentials, legacy services, history and Pi/Minecraft
process identities were preserved. Exact native 249/backend rollback is retained;
physical Services/Crown/VoiceOver acceptance remains owner review.

## Cached service execution health

Service observations now add `executionMode` (`continuous` or `periodic`),
`lastExitCode`, and `lastExitSignal`. `critical` denotes importance, not whether
a process must remain alive. `services.json` explicitly marks the jobs scheduler
periodic and room audio continuous; legacy configurations default to continuous,
while invalid modes remain null. Check private deployment configuration separately
from the repository copy when activating this change.

`lastExitCode` is the observed launchd job completion code, **not** the return code
of `launchctl print`. Never-exited/malformed values remain null; a terminating
signal invalidates any previous exit-code success. Existing `ok` still denotes
a successful status read. A loaded periodic job can be healthy while not running
if its last completion succeeded. Missing registration/results are not proof of
health. A nonzero completion, termination signal, or unloaded required job remains
visible to clients; one successful scheduler check is not proof of successful
individual jobs or guaranteed future scheduling.

These fields travel through the existing cached `subsystems.services.services`
map as well as `/api/v1/services`; no additional collector, polling, job execution,
service restart, or command permission is introduced. The app should continue
to honor collector freshness before interpreting a cached service result.
Deployed 2026-09-22 at 12:30 EDT as
`20260922T162806Z-periodic-service-health`. The candidate copied the installed
efficiency-release tree and overlaid only `jarvisd.py`, `services.json`, and the
new service-health tests; all 980 frozen Python tests passed. The daemon now uses
the frozen service configuration. Cached live state confirmed a fresh, loaded,
idle periodic scheduler with last exit 0 and no terminating signal. Required
status and empty control permissions were preserved. Authenticated passive state,
diagnostics, monitoring/history, and access-control checks passed.

Only jarvisd and its watchdog were cycled after device-worker/readback quiescence;
the watchdog's code/configuration were unchanged. Pi pane identities and protected
terminal/audio service identities were unchanged; the scheduler was not restarted.
Notifications remain off, incident history/configuration/SDKs were retained, and
no device command or job was replayed. The prior backend/plist is retained for
rollback. Signed iPhone build 211 is ready but not installed at this checkpoint;
build 210 does not yet interpret periodic-service metadata.

## Verification

From any directory:

```bash
/path/to/JARVIS/projects/operation-jarvis/jarvisd/verify.sh
/path/to/JARVIS/projects/operation-jarvis/jarvisd/verify-kasa-sdk.sh
/path/to/JARVIS/projects/operation-jarvis/jarvisd/verify-vesync-sdk.sh
```

The separate SDK gates use the existing vendor interpreters, block external
network/device/configuration access, and install nothing. Run all three gates
before deployment; see [Kasa](docs/kasa-write-safety.md) and
[VeSync write safety and maintenance](docs/vesync-write-safety.md).

This isolates project configuration and event/log storage in a temporary runtime,
runs the Python tests, parses LaunchAgent plists, and checks Python/shell syntax.
It does not start installed services or operate hardware. Prefer this wrapper to
raw discovery so tests cannot load live configuration. Entry-point imports now
use memory-only events; persistent history is opened explicitly in `main()` after
configuration validation. Core imports do not read configuration or start work.
Use `PYTHON=/path/to/python` to select the deployed interpreter.

Read-only health of an intentionally running daemon:

```bash
curl --noproxy '*' -fsS --max-time 5 http://127.0.0.1:8790/health
```

Health is not proof of authorization, state freshness, app behavior, or device
write correctness. Full native verification remains in
[`jarvis-app/scripts/verify-jarvis-app.sh`](../jarvis-app/scripts/verify-jarvis-app.sh).

## Deployment and rollback

Do not overwrite an installed plist with a template: the installed service may
use a frozen artifact and private environment overrides. Frozen artifacts must
include **`jarvisd.py`, `device-worker.py`, and the entire `jarvisd_core/` package**. Verify imports
from the staged artifact without relying on the checkout/current directory.
The write-safety updates also require the four matching vendor controller/CLI
files plus `air-purifier/air_purifier/write_safety.py`; retain/verify those source
backups and the helper's original existence with the backend rollback. See
[paired update ordering and retry limits](docs/device-adapters.md).

For an ordinary backend update, preserve runtime paths/history, retain the old
artifact/plists, and switch only the daemon's source/working-directory paths.
Stop the watchdog before the daemon; wait for asynchronous launchd unloading,
then start the daemon, check health/state, and restore the watchdog. Rollback
switches back to the prior artifact; never restore a stale event-file snapshot.

For the initial directory relocation, after owner approval:

1. Save installed daemon/watchdog plists and the old source in an owner-only
   rollback directory outside Git. Record baseline health and unaffected service
   identities. Prepare and test the new source before stopping anything.
2. Stop the resurrector, then the daemon, using their exact launchd labels.
   Preserve event/log data while no daemon writer is active.
3. Relocate runtime data to this directory's ignored `logs/`. Update installed
   plist paths, including `JARVISD_SERVICES_FILE`, `JARVISD_EVENTS_FILE`,
   `JARVISD_LOG_FILE`, stdout/stderr, working directory, and source path as needed.
   Retain other overrides; keep the existing frozen-artifact deployment model.
4. Start only the daemon. Verify `/health` and authorized read-only API contracts,
   then restore the resurrector. Check unrelated service/session identities.
5. Remove the obsolete app-owned source directory only after verification.

Rollback: stop resurrector then daemon, restore the prior source and plists,
move the **current** event/log history back to its old path (do not replace it
with a stale snapshot), start the prior daemon, verify health, then restore the
resurrector. Keep new source for diagnosis. Never replay commands or roll back
Pi sessions, device state, or scheduler databases as part of daemon recovery.

No app rebuild, signing, device installation, hardware write, or other service
restart is implied by a backend relocation.
