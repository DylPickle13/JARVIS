# Native app build and operations

## Immersive Watch terminal — build 274 installed on both devices

Owner request: 7.5 pt text, header and dock shown only on touch with auto-hide, hints
while hidden, no double-tap (**“proceed”**, installation **“go”**). Build **274** is
installed build-273 app inputs plus `WatchTerminalChrome.swift` (new),
`WatchTerminal.swift`, `WatchTerminalTests.swift`, `WatchTerminalView.swift`,
`project.yml` and `project.pbxproj` (frozen from `72f3238` plus `build274.patch`). See
[the design](watch-terminal-wrapping.md#immersive-terminal-and-75-pt-text--build-274).

Frozen validation passed **220 native tests, 395 shared cases (3 expected skips),
46 terminal tests, 196 artwork assertions, the watchOS simulator build and the signed
Release archive**. All four bundles carry build 274 and team `5GB5BU49Q8`, pass strict
`codesign` verification, have entitlements identical to 273, and are sealed. The
dependency lock is unchanged.

The Watch's local-network developer tunnel was intermittent. Two attempts stopped at the
read-only Watch identity gate with zero writes: `deployment/` (tunnel dropped 5 s after a
successful warm-up) and `deployment-retry1/` (warm-up timed out, RemotePairingError
1001). Within the same fresh owner approval, `deployment-retry2/` repeated only the
read-only warm-up (at most 3 times) until the tunnel was up. It passed both-device
preflight (iPhone wired, Watch local network, both at 273), then installed and launched
**274 once per device**. The installed version and the running process were verified
for each device. The script then stopped at its final read-only Watch version re-check
when the tunnel dropped again. An independent read-only inventory confirmed Watch 274
(`watch-final-version-manual-1.json`) at **21:49 EST, December 12, 2026**; no write was
retried. All 20 protected service records were unchanged, existing Pi panes were
preserved, and no service restart or terminal input occurred. Exact signed **273**
remains rollback. Physical acceptance remains owner review.

If the Watch tunnel is flaky: keep the Watch screen awake and on Wi-Fi (near the
iPhone it may use Bluetooth only), and warm the tunnel with a read-only
`devicectl device info apps` immediately before each identity gate.

Private artifact: `20261213T023757Z-build274-watch-immersive-terminal` (`deployment-retry2/result.json`, `DEPLOYED.txt`).

## Larger Watch terminal font — build 273 installed on both devices

Owner request **“make the terminal font bigger and more readable … only the terminal
text”**, plan approved with **“That sounds good proceed”** and installation with **“go”**.
Build **273** is installed build-272 app inputs plus four source files and the version
bump: `WatchTerminal.swift`, `WatchTerminalTests.swift`, `WatchTerminalView.swift`,
`project.yml` and `project.pbxproj` (frozen from `aec399d` plus `build273.patch`). See
[the change](watch-terminal-wrapping.md#readable-fixed-font--build-273).

Frozen validation passed **220 native tests, 391 shared cases (3 expected skips),
46 terminal tests, 196 artwork assertions, the watchOS simulator build and the signed
Release archive**. All four bundles carry build 273 and team `5GB5BU49Q8`, pass strict
`codesign` verification, have entitlements identical to 272, and are sealed in
`payload-manifest.json`/`payload-seal.txt`. The dependency lock is unchanged.

The first installer attempt stopped at the read-only Watch identity gate with zero
device writes: the Watch developer tunnel was idle (`tunnelState: disconnected`).
With fresh owner approval, `install-release-retry1.py` added only a read-only
app-inventory warm-up before each unchanged identity gate. It passed both-device
preflight (iPhone wired, Watch local network, both at 272), then installed and launched
**273 once per device**, independently version/process verified at **21:17 EST,
December 12, 2026**. All 20 protected service records were unchanged, existing Pi
panes were preserved, and no service restart or terminal input occurred. Exact signed
**272** remains rollback. Physical acceptance remains owner review.

Private artifact: `20261213T020638Z-build273-watch-terminal-font`
(`deployment-retry1/result.json`, `DEPLOYED.txt`; the stopped first attempt is
retained in `deployment/` with `SUPERSEDED.json`).

## Neural Core Connectome — build 272 installed on both devices

Owner request **“please install it on both now … and remove the voiceover”**,
revised to **“keep the color of everything the exact same as it was before, not
amber”**. Build **272** is installed build-271 app inputs plus the Connectome artwork
in the original silver-white, with no drawn or spoken status and a version bump
(commit `2ff575f` on `feat/neural-core-connectome`). Every other difference from 271's
sealed inputs is documentation or Mac-side scripts that are not bundled. See
[the candidate record](neural-core-connectome-candidate.md).

Frozen validation passed **220 native tests, 391 shared cases (3 expected skips),
46 terminal tests, 196 artwork assertions, the watchOS simulator build and the signed
Release archive**. The existing Clipboard pixel-test exclusion is unchanged. All four
bundles carry build 272 and team `5GB5BU49Q8`, pass strict `codesign` verification,
have entitlements identical to 271, and are sealed in `payload-manifest.json`/
`payload-seal.txt`. The dependency lock is unchanged and no portal or provisioning
change was requested.

The one-shot installer passed both-device read-only preflight (iPhone wired, Watch
local network, both at 271), then installed and launched **272 once per device**,
with independent version and running-process verification at **00:34 EST,
December 10, 2026**. All 20 protected service records were unchanged, existing Pi
panes were preserved, and no service restart or terminal input occurred.
Exact signed **271** remains rollback. Physical acceptance remains owner review:
widget appearance and animation, Watch memory headroom, Always-On, Reduce Motion
and VoiceOver were not observed on the devices.

Private artifact: `20261210T052631Z-build272-neural-core-connectome`
(`deployment/result.json`, `DEPLOYED.txt`).

## Watch terminal box rendering — build 271 installed on both devices

Owner request **“please deploy the fix”**. Build **271** is exact build-270 frozen
source plus four files: `WatchTerminal.swift`, `WatchTerminalTests.swift`,
`project.yml` and `project.pbxproj` (version bump). See
[the diagnosis and fix](watch-terminal-wrapping.md#padded-pi-box-rows--build-271).

Frozen validation passed **220 native tests, 391 shared cases (3 expected skips),
46 terminal tests, the artwork checks, the watchOS simulator build and the signed
Release archive**. The existing Clipboard pixel-test exclusion is unchanged. All four
bundles carry build 271 and team `5GB5BU49Q8`, pass strict `codesign` verification,
and are sealed in `payload-manifest.json`/`payload-seal.txt`; the dependency lock is
unchanged and no portal/provisioning change was requested.

The first build attempt stopped before any device write because Xcode 27.2 lacked
its Metal Toolchain (SwiftTerm's shader). It was installed with
`xcodebuild -downloadComponent MetalToolchain` and the build was rerun in a fresh
artifact; the stopped attempt is retained with `SUPERSEDED.json`.

The one-shot installer passed both-device read-only preflight (iPhone wired,
Watch local network, both at 270), then installed and launched **271 once per
device**, with independent version and running-process verification at **21:47 EDT,
December 3, 2026**. All 20 protected service records were unchanged, existing Pi
panes were preserved, and no service restart or terminal input occurred.
Exact signed **270** remains rollback. Physical acceptance remains owner review.

Private artifact: `20261204T015238Z-build271-watch-box-padding`
(`deployment/result.json`, `DEPLOYED.txt`).

### Watch developer re-pairing under Xcode 27

Before installation the Watch refused every developer tunnel with
`RemotePairingError 1035` (“device rejected the Bluetooth connection attempt”), and
CoreDevice showed cached October 20 details. With owner approval:

1. `xcrun devicectl manage unpair --device <watch CoreDevice ID>` removed only the
   Mac's stale developer pairing record (not the iPhone/Watch pairing or Watch data).
2. The user `remotepairingd` was restarted so the wired iPhone re-proxied the Watch.
   `remotepairingd` logged that the Watch “supports user-driven network pairing
   flows”, so it is not auto-paired through the iPhone and `devicectl manage pair`
   cannot find it.
3. Watches pair *into* the Mac, which only listens while Xcode 27's **Device Hub**
   (`Xcode.app/Contents/Applications/DeviceHub.app`, replacing Devices and
   Simulators) has **File → Pair Nearby Device** open. On the Watch:
   **Settings → Privacy & Security → Developer Mode**, select the Mac, confirm the code.

The Watch then re-paired with the same CoreDevice identifier (allowlist unchanged),
connected over the local network on watchOS 27.2.1, and loaded developer services.
Turning the Watch's Bluetooth off does not help: the Watch never advertises
`_remotepairing._tcp` on the LAN, and the Mac loses it entirely.

## Audit remediation — build 268 installed on both devices

Fresh owner **“ok try again now”** authorized the Watch-only completion. Both
read-only preflights passed at iPhone 268 / Watch 267, followed by the full immediate
Watch gates. **268 installed once and launched once on Watch**, independently
version/process verified. Final inventory readbacks confirmed **268 on both devices
at 16:24 EDT, October 20, 2026**. The previously updated iPhone was neither
reinstalled nor relaunched. Across all attempts, each device was installed and
launched exactly once; stopped attempts are retained below and were never replayed.

All 18 protected service records (17 continuous), Pi/Minecraft identities, current
backend source/configuration/authentication and ten-second history cadence were
preserved. Eight candidate/267-rollback signatures and both source/payload seals
were independently reverified. No connection reset, transport switch, uncertain-write
retry, household command, terminal input, provisioning change or service restart
occurred. **terminald hardening still requires separate activation approval**;
it was not activated by this app deployment. Physical UI acceptance remains owner
review, not a claim established by version/process checks.

Private artifact: `20261020T155300Z-build268-audit-remediation`.
Completion receipts: `deployment-watch-retry3/result.json` and
`final-deployment-verification.json`; iPhone installation evidence remains under
`deployment-retry2/`. Only signed 268 remains after the explicit rollback-removal
approval recorded below; no older exact signed rollback is retained. All authorizations are
consumed; never replay a completed or stopped installer. Future changes/rollback
require fresh scope, current installed-baseline checks and all preservation gates.

The owner acknowledged completion and approved commit/push and scoped stale-artifact
cleanup. That approval does not establish exhaustive physical UI testing or
authorize further device/service actions. The initial cleanup retained signed 268
and exact 267 rollback, along with audit/deployment evidence; the owner subsequently
explicitly removed the 267 archive as recorded below. Unrelated backups remain out of scope.

After verified publication of **`d0db9e9`**, the one-shot cleanup removed the obsolete
**266 signed archive** and compacted both temporary audit/remediation workspaces
into content/mode-verified private evidence archives before deleting the temporary
copies. Net allocated artifact usage fell **259.80 MiB**; observed volume free space
increased **232.63 MiB** (APFS/accounting and other activity can differ). That first
cleanup left signed **268** and exact **267 rollback** as the only primary archives.
All eight signatures, both source/payload seals, 4,517 retained evidence files and
7,257 compressed evidence entries were verified. The 266 source/tests/deployment
records and signing metadata remain, with a `primary-archive-pruned.json` marker;
historical 266 rollback references below do not describe current retention.

All 18 protected service records (17 continuous), Pi/Minecraft identities and backend/
configuration/authentication remained intact; cleanup performed no device action or
service restart. Unrelated backups were untouched. Receipt:
`owner-stale-cleanup-20261020/cleanup.json` in the 268 artifact. That same directory
retains `jarvis-app-audit.s0cMG3.tar.gz` and `jarvis-app-fixes.In1OWL.tar.gz`, with
per-entry manifests. Do not replay this completed cleanup.

The owner then explicitly authorized **“you can remove the rollback too”**. At
**16:41 EDT, October 20**, a separate one-shot cleanup removed **only the signed
267 archive** after preserving its signing metadata. Net allocated artifact usage
fell a further **118.88 MiB**; observed free space increased **93.63 MiB**. Current
signed **268**, its four bundle signatures and source/payload seals, and all 3,280
retained evidence files passed verification. The 267 source/test/deployment records
remain with a `primary-archive-pruned.json` marker. **No older exact signed rollback
remains in the retained release archives.** Historical 267 rollback references below
record earlier retention, not the current state.

All 18 protected service records (17 continuous), Pi/Minecraft identities and backend/
configuration/authentication were preserved. No device action or restart occurred.
Receipt: `owner-rollback-removal-20261020/removal.json` in the 268 artifact. Do not
replay this completed removal; future recovery must account for the absent older binary.

### Earlier partial deployment — iPhone 268; Watch 267

Fresh owner **“just try again”** authorized a distinct third attempt. At **16:16
EDT, October 20**, both devices passed identity/pairing, DDI, unlock and installed-
267 checks; observed transports were wired iPhone and wireless Watch. The exact
signed **268 installed once and launched once on iPhone**, with independent version
and process verification. The Watch then lost its developer tunnel at the immediate
identity gate, so **no Watch installation or launch was attempted**.

One separately recorded **read-only** Watch inventory query confirmed **267 at
16:18 EDT**; it did not retry installation or reset the connection. That attempt
left the release partially deployed. The subsequent Watch-only completion above
preserved the updated iPhone and rechecked the mixed versions and all device gates.
Do not replay any previous installer/authorization.

All 18 protected service records (17 continuous), existing Pi/Minecraft identities,
backend source/configuration/authentication and ten-second history cadence were
preserved. Both candidate/267-rollback source/payload seals passed again. No service
restart, physical household control, terminal input, connection reset or automatic
write retry occurred. Exact signed 267 remains rollback; physical UI acceptance is
still owner review. The terminal-server hardening was not activated by this work.

Private artifact: `20261020T155300Z-build268-audit-remediation`.
Partial-attempt receipts: `deployment-retry2/result.json`,
`deployment-retry2/watch-independent-version-summary.json` and
`deployment-retry2/partial-deployment-review.json`.

### Earlier zero-write deployment stops

Fresh owner **“my devices are connected now, proceed”** authorized a guarded
attempt on October 20. At **16:09 EDT**, the initial Watch identity query reported
`pairingState: paired` but `tunnelState: disconnected`. CoreDevice warned that it
could not establish a connection and returned best-available/cached details; these
do not establish current boot/unlock readiness. The guard stopped before Watch
DDI/unlock/version queries or iPhone preflight. **Zero installs and zero launches
on both devices.** No connection reset, automatic retry, terminal input or service
restart occurred. The attempt is closed and requires fresh owner readiness.

Before this attempt, the preservation baseline was reconciled read-only against
the active autonomous-recovery backend: 615 source files and 25 configuration
fingerprints, including two reviewed existing-device host-address updates. No
backend/configuration write was made. Authenticated loopback readiness, service
freshness and ten-second history cadence passed. After the stop, all 18 protected
service records (17 continuous), existing Pi/Minecraft identities and source/config/
authentication fingerprints remained intact. Signed 268/267 payload seals passed
again. Neither installed version was freshly queried at that stop; 267 was then
the last recorded successful deployment, not a new version readback.

Evidence in the artifact below: `deployment/result.json`,
`deployment/watch-initial-identity.json` and `deployment/stop-review.json`.
Do not replay this stopped installer or its consumed authorization.

Owner **“ready”** authorized a distinct attempt at **16:13 EDT**. The same initial
Watch gate again reported a paired but disconnected developer tunnel, with the
same warning that only cached/best-available details were available. Neither DDI/
unlock/version queries nor iPhone preflight were reached. Again **zero installs
and zero launches**, no reset or automatic retry. All 18 protected service records,
existing Pi/Minecraft identities and configuration/source/authentication checks
passed after the stop; both signed payload seals remained intact. This attempt is
also closed. Its separate evidence is `deployment-retry1/result.json` and
`deployment-retry1/stop-review.json`. Diagnose the developer connection rather than
replaying either consumed installer; disruptive connection recovery requires approval.

### Preparation and retained candidate

The owner initially approved deployment, then changed scope to **“ok just prep for
deployment, i have to head out now”** before any physical installation or launch.
Signed **268** was prepared without installation. That preparation created no
installation authorization or installer attempt; the later zero-write attempt is
recorded above. The plan again denies deployment until fresh owner readiness.
A terminal-server restart remains a separate approval.

The frozen 277-input release passed **220 selected native tests, 382 shared cases
(3 expected live skips), 46 terminal tests, six real-network tests, 2,316 render
assertions, both simulator builds and the signed archive**. The existing clipboard
pixel exclusion is unchanged. All eight 268/267 bundle signatures, unchanged
profiles/entitlements/dependency lock and source/payload seals passed. Existing
paid-team signing was reused without portal/provisioning updates. Exact signed
**267** remains rollback; the 268 archive must not be rebuilt before installation.

Private artifact: `20261020T155300Z-build268-audit-remediation`, including
`audit.json`, `payload-manifest.json`, `source-input-manifest-268.json`,
`PREPARATION_ONLY.txt` and final `preparation-completed.json`. The original
source-remediation evidence is durably copied under `prior-validation/`. Only this
run's generated caches and disposable simulator were removed; both signed payloads,
source seals and all 1,942 retained evidence files were reverified. No commit, physical-device write or service restart was
performed during preparation. At that stage the last successful app deployment
was 267 below. The later partial deployment is recorded above; current installed
versions must always be read afresh before a future installation.

The active backend had advanced beyond 267's historical preservation reference.
Preparation did not modify it. The subsequent read-only reconciliation is recorded
above; every future attempt must still verify the current baseline and preserve
all guards. Do not bypass or replay stale preservation gates. Normal both-device/immediate identity, pairing,
DDI, unlock, transport, installed-baseline and uncertain-write safeguards still
apply. terminald hardening is source-only, not activated by this preparation.
See [remediation details and limitations](audit-remediation-2026-10-20.md).

## Health-card typography — build 267 installed on both devices

Owner requested implementation and then **“please deploy now”** for the health-card
typography follow-up. The iPhone status uses `.title.weight(.semibold)` instead of
`.largeTitle.weight(.light)`; the Watch retains `.headline`. The chart heading uses
sentence case and semantic `.caption`/`.caption2` with medium weight, retaining the
Watch's cached-evidence qualifier. Numerical chart labels are unchanged. No graph
geometry, health logic, freshness, polling, history, controls or Neural Core changes.

Isolated frozen-source validation passed **20 dashboard tests, 374 shared cases
(3 expected skips), both simulator builds**, and healthy/issue phone/compact renders
in light/dark modes, including existing accessibility-size layout checks. Evidence:
`design-implementation/20261018T034859Z-health-typography/completion.json`.
Its disposable simulator and generated caches were removed; source, logs, xcresult
and rendered evidence remain. No physical device or service action occurred.

Sealed **267** freezes 274 inputs with six scoped source/test/documentation/version
changes over installed 266; both typography files byte-match the isolated candidate.
Full release validation passed **212 native tests, 374 shared cases (3 expected
skips), 39 terminal tests, 2,316 Neural Core render assertions, both simulator builds
and the signed archive**. All eight candidate/rollback signatures, byte-identical
profiles, unchanged entitlements/dependency lock, and source/payload seals passed.
The inherited baseline Clipboard pixel-test exclusion is unchanged; no new exclusion.

Fresh owner deployment approval and both-device/immediate identity, pairing, DDI,
unlock, installed-266 and pinned-transport checks passed. **267 installed once and
launched once on each device**, with independent version/process verification and
final version readbacks at **00:02 EDT, October 18, 2026**. All 18 protected service
records (17 continuous), existing Pi/Minecraft identities, backend/source/registry/
authentication, scheduler health policy and ten-second history cadence were preserved.
No reset, transport switch, uncertain-write retry or service restart occurred.
Exact signed **266** is retained for both-device rollback. The owner subsequently
confirmed the app was back and approved publication and stale-artifact cleanup;
this does not replace exhaustive physical UI testing. Never replay the completed installer.

Private artifact and successful receipt:
`20261018T035314Z-build267-health-typography/deployment/result.json`.
The frozen candidate source is immutable; this post-deployment documentation update
does not change the validated/signed runtime inputs. After verification, only this
run's generated build caches and disposable validation simulator were removed;
source, logs, xcresult, artwork and deployment evidence remain. Signed 267/266
payload/source seals and all eight signatures were independently rechecked afterward.
Cleanup receipt: the same artifact's `temporary-cleanup.json`.

After owner acceptance and verified publication (`478df94`), a separate one-shot
cleanup pruned the superseded **265** signed archive only: **118.88 MiB net allocated
artifacts** removed, with an observed **92.83 MiB** increase in volume free space.
Current signed **267** and exact signed **266 rollback** are the only remaining
primary archives; both source/payload seals and all eight signatures passed again.
All 3,616 retained evidence entries and the 18 protected service records were
preserved, along with existing Pi/Minecraft identities, configuration/authentication
and history cadence. Signing metadata and an explicit `primary-archive-pruned.json`
marker remain beside 265's source/test/deployment records. Unrelated backups were
untouched. Historical 265 rollback references below no longer describe retention.
Receipt: `owner-stale-cleanup-20261018T040504Z/cleanup.json` in the 267 artifact.
Do not replay this completed cleanup.

## State-error scoping and card-header removal — build 266 installed on both devices

The owner reported **Issue / State request failed** after build 265 and requested
removal of the top **SYSTEM / HEALTH — CACHED** line. Live authenticated backend
health and cached-state checks were healthy/HTTP 200 during diagnosis; this does
not prove every phone request succeeded. Two false-error paths were identified:

- iPhone health used `stateErrorMessage ?? errorMessage`; the general field could
  retain an older liveness failure after fresh state success. Both health views
  now consume state-read errors only. Watch command/relay-write errors no longer
  masquerade as state-read failures. Successful direct/accepted-relay state clears
  its dedicated error; genuine state failures remain visible.
- URLSession `URLError.cancelled` on GET requests was wrapped as a transport
  failure. Read cancellation now stays cancellation; superseded iPhone fetches
  cannot publish failures/state, and cancelled liveness reads remain silent.
  Uncertain device-write semantics and no-retry rules are unchanged. Liveness
  success cannot clear an actual authenticated state-read error.

The redundant noncompact card header is removed; actual issue notices, freshness,
chart context and cached-evidence accessibility explanations remain. The isolated
274-input candidate changes only nine runtime/test files over installed 265.
**211 native tests, 374 shared cases (3 expected skips), 39 terminal tests and both
simulator builds passed**; no new exclusions. Evidence:
`design-implementation/20261018T031300Z-health-error-header/completion.json`.
No device actions, backend/health-job change or service restart occurred during
that validation.

The owner subsequently approved both-device deployment. Sealed **266** freezes
13 scoped runtime/test/documentation/version changes over installed **265**, with
all nine validated fix files byte-matched to the earlier candidate. Full release
validation passed **211 native tests, 374 shared cases (3 expected skips), 39
terminal tests, 2,316 Neural Core render assertions, both simulator builds and the
signed archive**. All eight candidate/265-rollback signatures, byte-identical
profiles, unchanged entitlements/dependency lock and source/payload seals passed.
No new test exclusion or provisioning change was introduced; Cast exclusion and
original Neural Core remain unchanged.

Fresh owner **“it's ready”** authorized a distinct attempt after the two retained
zero-write stops below. Both-device and immediate identity/DDI/unlock/baseline
checks passed. **266 installed once and launched once on each device, independently
version/process verified, with final version readbacks on both at 23:31 EDT,
October 17, 2026.** Existing transport was wired iPhone and wireless Watch; no
connection reset/switch or uncertain-write retry occurred. All 18 protected service
records (17 continuous), existing Pi/Minecraft identities, backend/source/registry/
authentication, scheduler health policy and ten-second history cadence were preserved.
The final receipt/source/payload seals were independently rechecked. Physical UI
acceptance remains owner review; the stale-error regression is tested, not a promise
that every future network request succeeds. Exact signed **265** remains rollback.

Successful receipt:
`20261018T031900Z-build266-state-health-header/deployment-retry2/result.json`.
The owner subsequently confirmed healthy history returned and approved publication
and stale-artifact cleanup. The brief “Waiting for verified healthy history” period
followed a recorded ~10-second plug-collector failure around 23:32; the backend
then supplied complete healthy one-minute buckets. This is acceptance of the
reported health/history behavior, not exhaustive physical UI testing.

At **23:26 EDT, October 17**, the guarded installation stopped during the initial
Watch DDI-services query: CoreDevice **4000**, RemotePairing **1001**, timed out
establishing the negotiated network tunnel. Watch identity/pairing/transport had
passed; compatible DDI, unlock and installed-baseline checks were not completed.
**Neither app was installed or launched.** No connection reset, automatic retry,
service restart or device-control operation occurred. Post-stop checks preserved
all 18 protected service records (17 continuous), existing Pi/Minecraft identities,
backend/source/configuration/authentication, scheduler health policy and ten-second
history cadence. At that stop, the last verified installed versions remained 265.

Retained receipt:
`20261018T031900Z-build266-state-health-header/deployment/result.json`.
Exact signed 265 remains rollback. This stopped attempt was not replayed. Future
deployment/rollback needs fresh authorization, current-baseline reconciliation and
all both-device/immediate checks; never replay completed/stopped helpers.

Owner **“try again”** authorized a separate attempt at **23:27 EDT**. Its Watch
identity read succeeded, reporting paired, booted and Developer Mode enabled,
but `tunnelState: disconnected`. The required connected-tunnel gate stopped the
attempt before DDI/unlock/version queries or either device write. No reset or
retry followed; all protected-service/Pi/Minecraft/backend/history checks remained
preserved. Receipt: the same artifact's `deployment-retry1/result.json`, with the
exact read-only connection evidence in `watch-initial-identity.json`. Zero installs
and launches across those first two attempts; installed 265 was still the verified
baseline before the successful fresh attempt above.

## Owner-approved stale artifact cleanup — 2026-10-17 EDT

After owner acceptance and verified publication of the health fixes (`2c0c467`),
a one-shot exact-target cleanup removed **11 roots**: obsolete signed archives
263/264, generated archive/simulator/shared-build caches for 265/266, the retained
failed-265 candidate's simulator cache, and the isolated state-error/header
validation caches. **9.58 GiB net allocated artifacts** were removed; observed
volume free space increased **8.27 GiB**. The difference is filesystem accounting,
not a promise of identical APFS physical-space recovery.

Current signed **266** and exact signed **265 rollback for both devices** remain,
with eight bundle signatures and source/payload seals verified after cleanup.
All frozen source, 9,846 retained evidence files, xcresults, render evidence,
deployment/failure receipts and signing metadata were hash-verified. Superseded
archives have explicit `primary-archive-pruned.json` markers. Historical rollback
references to 263/264 below describe their deployments, not current retention.
Unrelated backups, backend releases, credentials, runtime state and simulators
were not removed. All 18 protected service records, existing Pi/Minecraft
identities and history cadence remained intact; no device action or restart.

Private receipt:
`20261018T031900Z-build266-state-health-header/owner-stale-cleanup-20261018T033800Z/cleanup.json`.
Do not replay this completed cleanup. Any future pruning needs a fresh exact plan
and preservation checks against the then-current installed/rollback releases.

## Cast health exclusion — build 265 installed on iPhone and Watch

Owner policy on 2026-10-17 removes Cast playback as a health requirement without
removing media controls or changing power. `SystemHealthPresentation` excludes
`family-room-tv` and `family-room-speaker` from required inventory and health rows;
`SystemVisualSummary` no longer builds the Cast playback group. Sensor, room-audio,
service and other device health rules remain intact. The scheduler exclusion is
active and retains truthful raw Cast diagnostics.

The owner authorized both-device deployment and readiness. Candidate **265** layers
seven scoped source/test/documentation/version changes over sealed installed **264**.
The initial frozen run exposed two native tests with obsolete Cast-inclusive group
counts (four failed assertions). That evidence is retained. Revision 2 replaces the
counts with exact Cast-free group-ID assertions, without any new exclusions, then
passes **205 native tests, 372 shared cases (3 expected skips), 39 terminal tests,
2,316 Neural Core render assertions, both simulator builds and the signed archive**.
All eight candidate/264-rollback bundle signatures, unchanged profiles/entitlements/
dependency lock and source/payload seals passed. Original Neural Core is unchanged.

After the initial readiness stop below, fresh owner **“try again now”** authorized
a distinct guarded attempt with the same sealed candidate. Both-device preflight
and immediate identity/DDI/unlock/baseline gates passed. **265 installed once and
launched once on each device, with independent version/process verification and
final version readbacks on both at 23:06 EDT, October 17.** Existing connections
were wired iPhone and wireless Watch; no transport reset/switch occurred. All 18
protected service records (17 continuous), existing Pi/Minecraft identities,
backend/configuration/authentication, scheduler health policy and ten-second
history cadence were preserved. No backend restart, physical device control,
credential change or uncertain-write retry occurred. Physical UI acceptance
remains owner review. Exact signed **264** remains rollback for both devices.

Successful receipt:
`20261018T025600Z-build265-cast-health-exclusion-r2/deployment-retry1/result.json`.

At **23:02 EDT, October 17**, the one-shot deployment stopped during the initial
Watch unlock-state query: `Failed to allocate RSD device`, mobiledevice error
`-402653181`. Watch identity/pairing/transport and compatible DDI checks had passed;
this is a developer-connection failure, not evidence that the Watch was locked.
No installed-app inventory or either app installation/launch was reached. **Zero
installs and zero launches on both devices**; no reset, failed-gate replay or
uncertain-write retry. The last independently verified installed baseline remains
264 at that stop; no installation had occurred. Post-stop checks preserved all 18 protected service
records (17 continuous), existing Pi/Minecraft identities, backend source/registry/
authentication, scheduler health policy and ten-second history cadence.

Retained evidence: `20261018T025600Z-build265-cast-health-exclusion-r2/deployment/result.json`.
The original failed-test candidate is `20261018T025200Z-build265-cast-health-exclusion`.
Both the initial stop and successful fresh attempt are retained. Do not replay
any completed/stopped helper. Future deployment/rollback needs fresh authorization,
current-baseline checks and all preservation gates.

## Watch health corrections — build 264 installed on both devices

The owner approved deployment of the [Watch history/menu/theme correction](telemetry-health.md).
**264 installed once and launched once on each iPhone/Watch, independently
version/process verified with final version readbacks at 22:22 EDT, October 17,
2026.** Actual connections were USB iPhone and wireless Watch. Both read-only
preflights confirmed 263; exact signed **263** remains rollback for both.

Frozen 274-input validation passed **205 selected iPhone tests**, **371 shared
cases (3 expected skips)**, **39 terminal tests**, **2,316 original Neural Core
render assertions**, both simulator builds and the signed Release archive.
The existing baseline-reproduced plain Paste pixel exclusion is unchanged; no
additional exclusions or release-test reruns were needed. All eight candidate/
rollback bundle signatures, byte-identical profiles, unchanged entitlements/
dependency lock and source/payload seals passed.

The candidate layers only fourteen runtime/test/documentation/version changes
over sealed 263. Direct history availability is endpoint-bound and independent
of incoming phone state provenance, so relay snapshots no longer cancel/restart
a healthy history loop. Real direct failures, background/endpoint changes,
stale data, covered views and Always-On remain gated. No polling/freshness limits
are loosened. The separate three-dot chooser is removed; direct exception-row
sheets remain. The background uses the same themed glass helper as other cards.

Fresh owner authorization was bound to exact payload/helper hashes. Both-device
identity, pairing, compatible DDI, unlock and baseline gates passed before either
write, then again immediately per target. The existing observed transport was
pinned and rechecked; no connection switch/reset, uncertain-write retry, cleanup,
service restart, backend deployment or terminal input occurred.

All **18 protected service records** (17 continuous), existing Pi/Minecraft
identities, current cooldown backend, repaired registry, configuration/authentication
and ten-second history cadence were preserved. Original Neural Core is unchanged.
The owner subsequently reported “it works” and approved publication and stale
native-artifact cleanup. That confirms owner acceptance of the follow-up, not
exhaustive gesture/Crown/VoiceOver testing.

Private receipt:
`20261018T021200Z-build264-watch-health-followup/deployment/result.json`.
Final independent seal/evidence verification is retained beside it. Never replay
completed installers; future rollback/deployment needs fresh authorization,
current-baseline checks and all preservation gates.


## Telemetry health — build 263 installed on iPhone and Watch

The owner-selected [Telemetry redesign](telemetry-health.md) is **installed and
independently version/process verified on both devices at 21:56 EDT, October 17,
2026**. Installation and launch were each attempted once per device, followed by
independent final version readbacks. iPhone used owner-approved USB; Watch used
wireless. Both initial installed baselines were verified as **262**, so exact
signed **262** is retained as rollback for both. Signed 261/260 and earlier
failure evidence remain retained.

Frozen 274-input validation passed **204 selected iPhone tests**, **369 shared
cases (3 expected skips)**, **39 terminal tests**, **2,316 original Neural Core
render assertions**, both simulator builds and the signed archive. Twelve
candidate/262/261 bundle signatures, unchanged profiles/entitlements/dependency
lock and source/payload seals passed. The previously baseline-reproduced plain
Paste pixel test remains the only native exclusion. The first release test run
also had one foreground-refresh case fail; its evidence is retained. Ten isolated
baseline repetitions and three full AppState repetitions on each baseline/candidate
passed, followed by a fresh complete 204-test pass on unchanged source with no
additional exclusions. The initial foreground failure's root cause is unconfirmed.

The first device attempt stopped with **zero installs/launches** because its
wireless-only scope did not match the iPhone's wired connection. Watch readiness
and inventory had passed at 262. After the owner explicitly approved USB iPhone /
wireless Watch, a distinct one-shot helper retained that stop and passed all
fresh both-device and immediate identity/DDI/unlock/inventory gates. No stopped
helper or uncertain write was replayed.

All **18 protected service records** (17 continuous), existing Pi panes,
Minecraft identities, current shared-Claude-cooldown backend, repaired registry,
configuration/authentication and ten-second history cadence were preserved.
Original Neural Core sources are unchanged. No service restart, backend deployment,
terminal input, credential/profile/dependency change or cleanup occurred.
Physical appearance, scrolling/inspection, Crown and VoiceOver acceptance remain
owner review; installation verification is not visual acceptance.

Private receipt:
`20261018T013600Z-build263-telemetry-health/deployment-wired-20261018T015319Z/result.json`.
Do not replay either installer. Future deployment or rollback requires fresh
authorization, current-baseline reconciliation, exact seals and every guard.


## Neural Core restoration — build 262 installed on iPhone

The owner requested removal of the Neural Core changes after seeing build 261.
Only shared widget artwork/telemetry/accessibility and widget-specific reload
changes are reversed; Claude app cards, backend and Pi-desk remain. Core artwork,
animation wrapper, telemetry and render fixture match retained build 260 exactly.
Candidate 262 layers nine source/test/version changes onto installed 261's frozen
270-input source. At **18:53 EDT**, 202 iPhone tests, 353 shared cases (3 expected
skips), 39 terminal cases, 2,316 artwork assertions, both simulator builds and all
eight candidate/rollback signatures passed. Profiles, entitlements and dependency
lock are unchanged; source/payload seals passed. Exact signed 261 is rollback,
with 260 also retained.

Owner **“you can deploy to it wirelessly now”** authorized a new one-shot
iPhone-only attempt. Fresh and immediate wireless identity/DDI/unlock/inventory
gates passed. **262 installed once over `localNetwork`, launched once, and was
independently version/process verified at 19:13 EDT**, with final version readback.
All 18 protected service records (17 continuous) had no protected PID changes;
Pi/Minecraft identities, backend/registry/authentication and ten-second history
cadence were preserved. Final source/payload seals and eight bundle signatures
passed. No protected service restart, terminal input or write retry occurred.
No direct Watch action; automatic companion delivery was not queried.
Physical widget appearance remains owner review. Receipt:
`20261017T224820Z-build262-neural-core-restore/deployment-20261017T231050Z/result.json`.
Do not rebuild or replay the completed installer.

The active backend baseline is now `20261017T213141Z-provider-quotas`, retaining
the verified October 11 address-repair registry. Any new native preservation guard
must verify that current release, not replay the historical build-261 guard.
See [current reversal status](../../docs/provider-quotas.md#neural-core-reversal--build-262-installed-on-iphone).

## Codex/Claude tracking — installed build 261

**Build-261 history:** installed/version/process verified on both devices at
**17:27 EDT, 2026-10-17**. The separately authorized backend activated at
**17:39 EDT**, and Pi-desk files were installed on all three hosts at **17:44 EDT**.
Both provider caches are live. Existing main-Mac Pi-desk viewers still need
closing/reopening; physical native/widget acceptance remains separate.
See [complete rollout](../../docs/provider-quotas.md#backend-and-pi-desk--deployed-2026-10-17).
Validation and the retained native attempt history follow.

Owner authorized Xcode repair and proceeding with connected devices on
2026-10-17. Metal and the matching CoreSimulator service are now operational.
Frozen 270-input native validation passed **202 iPhone tests**, **353 shared cases**
(three expected live skips), **39 terminal cases**, both simulator builds and the
signed Release archive. The existing plain-Paste pixel exclusion is unchanged.
All eight candidate/rollback signatures, byte-identical profiles, unchanged
entitlements/dependency lock and source/payload seals passed. Exact signed
**260** remains rollback; no portal/provisioning changes were requested.

The iPhone passed allowlist/identity, DDI, unlock and installed-260 checks. Watch
identity/DDI passed, but its unlock-state read stopped on RSD allocation error
`-402653181`, before app inventory or either installation. This does not establish
that the Watch was locked. No app install/launch, connection reset, live JARVIS
service restart, Pi input or failed-gate retry followed. Fresh owner readiness and
all immediate gates remain required. Backend/Pi-desk activation is not included in
this native-only candidate. Keep the original stop and do not rerun its helper.

A fresh owner **ready** response authorized a separate zero-write preflight at
**17:06–17:07 EDT**. The iPhone again passed all checks at build 260. Watch
identity passed, but its DDI read failed before unlock/inventory on a Bluetooth
tunnel invalidation (`RemotePairingError 1007`, L2CAP channel-open failure).
No installer or launch was invoked, and neither failed helper was replayed.
Both original stops are retained.

Owner then requested **“try watch again now”**. A new read-only preflight at
**17:10 EDT** passed both devices' identity/DDI/unlock/inventory gates at **260**.
The first one-shot installer stopped before device writes because its historical
backend baseline predated the verified **2026-10-11 address repair**. Read-only
reconciliation verified that only the registry path and three device hosts differ;
the daemon source, registry structure/policies and repair receipts remain intact.
A new helper pinned the exact existing launcher/registry hashes without changing
the backend or replaying the stopped helper.

That helper passed backend preservation and iPhone readiness, but Watch's repeated
unlock-state query failed at **17:16 EDT** with RSD allocation error **-402653181**.
This is a developer-connection failure, not proof of a locked Watch. **Neither
installer reached an app-install or launch boundary.** Both devices' last verified
build was 260; 261 was still uninstalled. Post-stop read-only checks preserved backend
source/configuration/authentication, registry, Minecraft identities and ten-second
history cadence. No service restart, reset, Pi input or failed-device-gate replay
occurred. Retain all stops and require new owner scope/readiness before another
device attempt; backend/Pi-desk activation remains separate.

A further owner **“try again now”** authorized a new integrated guarded attempt
at **17:19–17:20 EDT**. Watch identity, compatible DDI and **unlocked** state passed,
but installed-app inventory failed when the Bluetooth developer tunnel dropped
(`RemotePairingError 1007`, transport Read EOF `-6753`). The attempt stopped
before the iPhone checks and before any app install/launch. Post-stop backend
preservation checks passed. No failed helper/check was replayed, no connection
was reset and no service was restarted. A fresh owner decision remains required.

After the owner restarted the Watch and said **“ready, try now”**, a new
one-shot attempt at **17:24–17:27 EDT** passed both-device readiness and every
immediate per-target gate. **Build 261 was installed once on each iPhone and
Watch**, with independent installed-version and running-process verification
on both, including final version readbacks. Candidate/rollback seals, 270 frozen
inputs and all eight bundle signatures passed again.

All **18 protected service records** (17 continuous), existing Pi panes,
Minecraft/gateway identities, backend source/configuration/authentication,
the verified address-repair registry and ten-second history cadence were
preserved. No service restart, terminal input, credential/profile/dependency
change, failed-write replay or cleanup occurred. Exact signed **260** remains
rollback and every earlier failure receipt is retained. Physical quota layout,
widgets and VoiceOver acceptance remain owner review. Backend/Pi-desk deployment
was performed separately afterward under new owner authorization; see the current
status above. The native installer itself restarted no service.

Private evidence: `20261017T205400Z-build261-provider-quotas`, with final receipt
`deployment-20261017T212425Z/result.json`.
See [provider quotas](../../docs/provider-quotas.md) for implementation and status.

## iPhone terminal links — installed build 260

Owner approved installation on 2026-10-07 and supplied fresh readiness after two
read-only Watch developer-service failures. A new check passed both allowlisted
devices' identities, compatible DDI, unlock state and installed-259 baselines;
the installer repeated all immediate gates. **260 installed once per device**
from the exact audited archive, with both versions independently verified at
**11:30 EDT**. iPhone launch/current process is verified. The Watch launch returned
a PID, but that process was absent at the follow-up and independent read-only
check. Watch launch/physical acceptance remains owner review; no install or launch
was replayed. The original stopped installer receipt is retained.

Frozen 269-input validation passed **202 iPhone tests**, **347 shared cases**
(three expected live skips), **39 terminal cases**, both simulator builds, and
eight candidate/rollback signature checks with byte-identical profiles and
unchanged entitlements/dependency locks. The existing plain Paste pixel exclusion
remains. An offline builder stopped after passing native tests because Xcode had
already shut down the dedicated simulator; a new continuation retained that stop
and completed the remaining checks/archive without altering tested sources.

Read-only post-verification preserved all **18 service records** (17 continuous),
existing Pi/Minecraft/gateway identities, current verified network-only frame
backend, configuration/authentication and ten-second history cadence. The
preservation helper was updated to verify that backend release's explicitly
retained preceding registry against its exact declared path/hash and immutable
configuration receipt; no protection gate was removed. No service restart, Pi
input, manual live tmux reload, credential/profile/dependency change, portal
update, reinstall, relaunch retry, physical output test or pruning occurred.
Exact signed installed **259** remains rollback. Private evidence:
`20261007T150514Z-build260-terminal-links`. See [interaction and limits](iphone-terminal-links.md).

## Token rollout reversal — installed build 259

Owner requested undo on 2026-10-06. Pre-enrollment API/client/Watch behavior is
restored; provisioning code and helper are removed. The five build-258 oMLX
runtime/regression inputs remain byte-identical. Explicit device-local removal
is limited to `jarvis.api.configuration.v1` and `jarvis.api.enrolled.v1`, with
attribute-only absence verification. It never reads/exports a credential or
clears legacy tokens, endpoints, SSH credentials or app data. Phone: Settings →
Connection → Token rollout removal. The Watch removal sheet is requested with
reviewed `-jarvisRemoveTokenRollout` launch argument; deletion still requires the
owner's button press. Do not infer cleanup from installation.

**259 installed once per iPhone/Watch**, independently version/process verified
at **16:38 EDT, 2026-10-06**. The owner supplied fresh readiness after the earlier
zero-write Watch developer-tunnel failures. A new scoped continuation checked the
same signed artifact, both devices and every immediate gate; no failed installer
was replayed. All 18 service records (17 continuous), backend/config/authentication,
Pi/Minecraft/gateway identities and ten-second history cadence were preserved.
Post-install verification passed all 16 candidate/preserved bundle signatures,
profiles/entitlements and source/payload seals. A later owner-approved request
to reopen the Watch removal screen stopped on a lock-state resource-allocation
failure **before any app relaunch**. The owner then deferred the unused Watch
record: no retry/reset/cleanup is pending. Earlier removal success was reported
without explicitly identifying a device; do not claim both vaults cleared.
Future removal requires a fresh owner request. Installation does not prove
credential deletion or physical UI acceptance.

Pi Desk's exact preceding helper/tests are restored; 202 tests passed. Its first
rollback stopped before any write/signal on an outdated backend baseline. That
stop is retained. A new owner-authorized attempt against the verified newer
picture-frame-health release restored only helper/manifest entry and reconnected
one existing child, with unchanged supervisor/viewers/agents and ten fresh sessions
verified at 16:39 EDT. No daemon/watchdog/model restart, backend credential change,
physical output test, remote-host update or GUI focus switch occurred. Preserve
sealed 257/258, exact signed 256 recovery and both success/failure evidence. Existing
policy remains trusted-network. See [retained oMLX contract](omlx-loaded-models.md).


[App overview](../README.md) · [Architecture](architecture.md) · [Documentation index](README.md)

Use this guide to build, test, and prepare the app for installation. Installing on a device still needs owner approval. Before using an archived command, check its version, device target, and signing setup.

## Health-first compact Home controls — installed build 256

Owner approved the unchanged 44-point Watch control row **below health**, matching
unchanged iPhone Home. Only runtime delta is relocation of the identical health
component; all sizes, warnings, accessibility and input/write safeguards remain.
Frozen 259-input verification passed 336 shared cases (three expected live skips),
184 native tests, 37 terminal tests, both simulator builds and the full signed
archive/profile/entitlement/dependency/source/payload audits.

The first Watch lock-state query failed with resource-allocation error -402653181
at **23:16 EDT**, before invoking either installer. Failure/zero-write evidence
is retained. After owner **“ready”**, a new scoped continuation rechecked both
allowlisted devices and artifacts, waited ten seconds for read-only CoreDevice
resources to unwind and used the unchanged one-shot installer with every immediate
gate intact. **256 installed once on each iPhone/Watch**, independently version/
process verified at **23:20 EDT on 2026-10-05**. Final verification repeated eight
candidate/rollback signatures and both source/payload seals.

All 18 protected service records (17 continuous), existing Pi/Minecraft/gateway
identities, backend/configuration/authentication and history cadence are preserved.
Policy/binding/receipt files and all six producer plists are byte-identical; cached
state is Voice On, Barn Door Off. No service/control change, physical output test,
failed-gate bypass, write retry, connection reset, credential/dependency/profile
change, rebuild or pruning occurred. Exact signed **255** is immediate rollback.
Owner accepted the result and authorized commit/push and verified stale-artifact
cleanup. Physical Crown/page-swipe/VoiceOver commissioning remains separate.
Do not rerun completed/failed helpers.

### Compact sizing revision — build 255 history

Owner approved native-only compact cards with **“yes please”**, then **“ready”**
after the first Watch resource-allocation check stopped before either installer
boundary. A new scoped zero-prior-write continuation passed both devices' fresh
identity/DDI/unlock/baseline/seal checks and used the unchanged one-shot installer
with all immediate gates intact. **255 installed once on each iPhone/Watch** and
was independently version/process verified at **22:59 EDT on 2026-10-05**.

Phone cards are **54 points**, matching smart plugs; Watch cards form a **44-point
side-by-side row above health** at normal text sizes. The title is **Voice** and
static subtitles are removed. Warnings, accessibility, Crown/page handling,
confirmation ownership and every command safeguard remain. Physical acceptance
is owner review.

Frozen validation passed **336 shared cases** (three expected live skips),
**184 iPhone tests**, **37 terminal tests**, both simulator builds and signing/
profile/entitlement/dependency/source/payload audits across **259 inputs**.
Final verification repeated eight candidate/rollback signatures and both artifacts'
source/payload seals; all 18 protected service records (17 continuous), existing
Pi/Minecraft/gateway identities, backend/configuration/authentication and history
cadence are preserved. Policy/binding/receipts and all six producer definitions
are byte-identical. Cached state is Voice On, Barn Door Off. No backend/service/
control/credential/dependency change, physical output test, failed-gate bypass,
write retry, connection reset or pruning occurred. Exact signed **254** is immediate
rollback. Original failure receipts are retained; do not rerun completed helpers.
See [Home controls status and rollback](home-automations.md).

### Original Home feature/backend deployment — build 254

Owner-approved Home controls deployment activated the backend and six affected
speech producers on 2026-10-05 EDT. Automatic Voice is On; Barn Door remains Off
with its cloud revision unchanged. Existing opt-ins, sensor/speech safeguards,
shared Session 10/Pi identity, configuration and history remain preserved. No
cloud mutation or physical output test was performed.

Native **254** was installed once on each allowlisted iPhone/Watch and
independently version/process verified at **22:13 EDT on 2026-10-05**. Frozen
verification passed 335 shared cases (three expected skips), 180 iPhone tests,
37 terminal tests, both simulator builds and signing/profile/entitlement/lock/
source/payload audits. All eight candidate/rollback signatures and both seals
passed again after installation. Exact signed build 253 rollback is retained.

Two earlier Watch lock-state RSD allocation failures (-402653181) stopped before
any app-install attempt. After owner **reconnected**, a new scoped continuation
retained both failures/baselines, verified zero earlier app writes, passed both
devices' fresh readiness/seal checks, allowed a bounded ten-second resource-unwind
pause, and used the unchanged one-shot installer with all immediate gates intact.
Neither installation was retried; no failed check was bypassed. All 18 protected
service records (17 continuous plus the periodic runner), existing Pi panes,
backend/source/registry/configuration/authentication, Minecraft/gateway/Pi
identities and 10-second history cadence were preserved during app installation.
No service restart, connection reset, reboot/unpair/uninstall, credential/profile/
entitlement/dependency change, rebuild or pruning occurred. Final shared state is
Automatic Voice On, Barn Door Off; backend health is healthy. Physical Home card/
Crown/VoiceOver/audio commissioning remains owner review. Source commit/push was
separately authorized after the accepted build-256 placement revision.
See [Home controls status, validation and rollback](home-automations.md#deployment-status--2026-10-05-edt).

## Informational bot health — installed build 253

Owner approved the backend update and matching iPhone/Watch rollout on
2026-10-05. Backend `20261005T230631Z-informational-bot` is installed and verified;
its optional bot policy no longer affects overall health, while actual
running/readiness/error observations remain visible. Sensor failures and their
reader latch are unchanged. See [backend policy and deployment](../../jarvisd/docs/minecraft-services.md#informational-bot-health-policy--deployed).

Native **253** was installed once on each allowlisted device and independently
version/process verified on both at **19:21 EDT on 2026-10-05**.
Only five shared model/health/test files and two version inputs differ from the
exact installed-252 source; the remaining 247 frozen inputs retain prior bytes.
327 shared tests (three expected skips), 177 iPhone tests, 37 terminal tests and
both simulator builds passed. All eight candidate/rollback bundle signatures,
byte-identical paid-team profiles, unchanged entitlements/dependency locks and
source/payload seals passed. Exact installed build 252 remains retained.

Both-device readiness passed immediately before backend activation at 19:15 EDT,
but the app installer's repeat Watch unlock check failed before its physical-write
boundary: CoreDevice -1 / mobiledevice resource allocation -402653181. **Neither
app was installed or launched by that attempt.** The stopped receipt remains
`deployment/initial-result-stopped.json`. After a fresh owner **ready** response,
a scoped continuation checked that no physical write had been attempted, passed
both-device identity/allowlist/DDI/unlock/baseline-252 checks, retained the original
baseline/failure evidence and ran the unchanged audited one-shot installer. Phone
and Watch each received their first/only installation; neither was retried.

Final checks independently verified both installed versions and running processes,
all eight candidate/rollback bundle signatures and both source/payload seals.
All 18 protected service records (17 continuous plus the periodic runner), existing
Pi panes, backend/source/registry/config/authentication, Minecraft/gateway/Pi
identities and 10-second history cadence were preserved. The app installation
restarted no service, rebuilt no sealed product and changed no credentials,
profiles, entitlements or dependencies. The dedicated simulator is Shutdown.
Physical card/detail/Crown/VoiceOver acceptance remains owner review.

Private evidence: `20261005T230631Z-build253-informational-bot`. No rollback,
archive, failed-attempt evidence or generated cache was pruned. Backend and native
installation remain separate operations; the app installer restarts no services.

## Current recovery retention and cleanup

Current signed recovery archives are **274** (installed and independently verified on
both devices) and **273** (exact immediate signed rollback). After the build-274 commit
[`07bce80`](https://github.com/DylPickle13/JARVIS/commit/07bce80), owner-requested cleanup at
**21:51 EST, December 12, 2026** pruned the superseded **272** signed archive, keeping its
metadata and `primary-archive-pruned.json`, plus the regenerable 274 build caches:
**3.15 GiB allocated**. **6,222 retained evidence files** and both 274/273 seals and
signatures passed before/after; all 20 protected service records and Pi panes were
unchanged. Receipt: `owner-commit-cleanup-20261213T025127Z/cleanup.json` in the 274
artifact. The earlier 273-era cleanup is recorded below. After the build-273 commit
[`1a3191d`](https://github.com/DylPickle13/JARVIS/commit/1a3191d) was pushed, the owner
requested removal of stale rollbacks and backups. At **21:20 EST, December 12, 2026**,
the superseded signed archives **270** and **271** and the regenerable 272/273 build
caches (`simulator-derived`, `archive-derived`, `shared-build`) were removed:
**6.25 GiB allocated** across 8 exact roots, with an observed **5.46 GiB** free-space
increase. The pruned archives' plists, profiles, entitlements and signature reports
are retained in `pruned-archive-metadata/` with `primary-archive-pruned.json` markers;
their recovery references are historical, not runnable. **5,009 retained evidence
files** (sources, manifests/seals, logs, test results, deployment receipts) passed
before/after hash verification, and both 272/273 payload seals and all eight bundle
signatures passed before and after. A leftover `JARVIS Build 208 Validation` simulator
and session scratch files were also removed. All 20 protected service records and
existing Pi panes were unchanged. Receipt:
`owner-commit-cleanup-20261213T022031Z/cleanup.json` in the 273 artifact.

On follow-up owner approval (**“you can remove those too”**) the September
`signing-renewal/private-rollbacks/` (builds 148–157 LaunchAgent plist backups) and
`signing-renewal/candidates/` (builds 148–153 candidate records) were removed, along
with the private `ip-change-backup-20261124T000516` and
`cast-speakers-update-20261210T020739Z` configuration backups: **76 files, 19.91 MiB**.
Only names and sizes are recorded (`cleanup-backups.json` beside the receipt above);
credential-bearing contents were not copied. `room-session10-cutover` was kept because
the live `room-audio-session10` LaunchAgent logs there and it retains conversation
history. Departure-greeting recovery state and the superseded 271 attempt's evidence
were also kept. All 20 protected service records and existing Pi panes were unchanged.
Earlier cleanup follows; its retention statements describe the state at that time.

Owner-approved cleanup after build 247 removed **five obsolete secondary rollback
archives** (builds 127, 239, 240, 241 and 242), the unused ignored
`JARVISKit/.build/` cache, superseded validation source copies and duplicate
temporary renders: **1.17 GiB of allocated artifacts** removed.

After the names rollout was committed/pushed and visually accepted, additional
owner-approved cleanup removed the obsolete build-246 signed archive, reclaiming
**111.75 MiB allocated**. Build-248's session-created build caches had already been
removed after deployment, releasing **2.91 GiB**; its archive and evidence remain.

Current signed recovery archives are **256** (independently installed/version/process
verified on both devices) and **255** (exact immediate signed rollback). Both devices
independently verify 256. After owner acceptance and explicit commit/push/cleanup
approval, feature commit [`a8de79d`](https://github.com/DylPickle13/JARVIS/commit/a8de79d9511dab6f82e98ed95cfc9e1f26e60cbb)
was pushed and remote HEAD verified. Fresh checkout verification passed **942 backend
tests**, Python syntax and LaunchAgent gates; signed native release validation remains
336 shared / 184 iPhone / 37 terminal cases and both simulator builds.

At **23:36 EDT on 2026-10-05**, owner-authorized cleanup removed **14 generated
build caches** and obsolete primary signed archives **251/252/253/254**, across
**18 exact roots**: **14.38 GiB allocated artifacts removed**, with an observed
**12.82 GiB increase in available disk space**. Source snapshots, source/payload
manifests and seals, audits, deployment/failure receipts, all logs/test-result
bundles and the removed archives' plist/profile/entitlement/signature metadata
remain. **7,907 retained evidence files** passed before/after hash verification.
The current 256 and exact 255 rollback passed both source/payload seals and all
eight bundle signatures before/after cleanup. No current signed payload was rebuilt.

All 18 protected service records (17 continuous), existing Pi panes, backend/
configuration/authentication/history/Minecraft/gateway identities and byte-identical
policy/binding/receipts/six producer definitions are preserved. No service/device/
control action, credential/profile/dependency change or global/IPC/security/backup
cleanup occurred. Unrelated picture-frame work was neither staged nor touched.
The initial preparation stopped before deleting anything when its unrelated-doc
snapshot changed concurrently; its original failure and zero-deletion proof remain.
A new scoped pass kept every deletion/seal/evidence/process guard and recorded foreign
edits without freezing or restoring live documentation. Private build-256
`owner-commit-cleanup-20261006T032758Z/cleanup.json` records the measurements and
checks. Pruned builds 251–254 have `primary-archive-pruned.json` markers; their old
recovery references are historical, not runnable. Earlier cleanup follows.

The historical cleanup below preceded the 253/254/255/256 rollouts. On **2026-10-05 at 17:35 EDT**, after the app change set was
committed/pushed and the owner requested cleanup, **15 generated caches** and the
superseded signed binary archives **248/249/250** were removed: **13.09 GiB net
allocated artifacts**, with an observed **11.79 GiB increase in free disk space**.
No archive or cache was removed during the deployment itself.

Current/rollback source/payload seals and all eight bundle signatures passed before
and after cleanup. Every historical frozen source, manifest/seal, audit, deployment/
failure receipt, log and test-result bundle remains; the three pruned archives'
plists, profiles, entitlements and signature reports were also retained. Frozen
source inputs were not deduplicated or modified. The live/prior backend and history
backup remain intact. All 18 protected service records, existing Pi panes, backend/
registry/config/authentication and Minecraft/gateway/Pi identities were preserved;
unrelated backup-project edits were untouched. No service/device lifecycle action,
credential/profile/dependency change or rebuild occurred.

Private build-252 `stale-artifact-pruning.json` records all 18 exact deletion roots,
**9,518 evidence files verified by hash**, measured allocation/free-space deltas and
before/after verification. Builds 248/249/250 carry `primary-archive-pruned.json`
markers; their recovery references are historical, not runnable archive selections.
Unclassified private rollback/candidate directories, active IPC, global caches and
unrelated project/security backups were not pruned. Broader physical Crown/
VoiceOver acceptance remains owner review. Earlier cleanup is recorded below.
At the earlier build-248 cleanup, all four then-retained payload seals,
four-bundle signatures and frozen source manifests were verified before and after
pruning 246. Every non-binary byte of
build-246's frozen sources, audit, payload manifest/seal, deployment record, logs
and test results was retained. All 18 protected service records and existing Pi
pane identities were unchanged; unrelated Pi Desk work was untouched. The private
build-248 `stale-artifact-pruning.json` records removal and retention checks.
The live backend and exact prior backend rollback, including source/plists and
history backup, remain retained; unrelated project/security backups were not
classified as stale merely because their names contain “backup”.

Every historical frozen release source, audit, payload manifest/seal, deployment
record, test log and result bundle remains. Pre-release validation evidence moved
byte-for-byte from the two dashboard cache directories into builds 246/247's
`pre-release-validation/evidence/`; private release-plan references were updated
before those superseded scratch directories were removed. The private build-247
`stale-artifact-pruning.json` records the exact removals and retention checks.
No runtime configuration, credentials, services or Pi history were removed.
Historical retention statements below describe the state at their original time.

## Minecraft list deduplication — installed build 252

Owner feedback identified duplicate Minecraft rows in build 251's Services and
Minecraft details. The native-only correction uses disjoint list scopes on iPhone
and Watch, including a non-Minecraft default. Exact-ID filtering leaves legacy/
lookalike services visible. Complete backend inventory, overall-health evidence,
readiness/freshness semantics, terminal/input ownership and cadence are unchanged.

Validation passed **323 shared cases (3 expected skips)**, **177 iPhone tests**,
both simulator builds, **916 backend tests**, **37 terminal contracts** and source/
scheduler checks. The dedicated unsigned-validation simulator returned to Shutdown;
its 254-input source copy, manifests, test log/result bundle and caches are retained.
Frozen release verification repeated **177 iPhone tests**, **323 shared cases (3
expected skips)**, **37 terminal contracts** and both simulator builds. Candidate
252 and exact signed rollback 251 passed eight bundle signatures, byte-identical
paid-team profiles, unchanged entitlements/dependency locks and source/payload seals.
No rebuild followed sealing.

The first read-only Watch lock-state request failed with CoreDevice error -1 and
mobiledevice resource-allocation error -402653181 without writes. After owner-ready
confirmation, fresh guarded identity/allowlist/pairing/compatible developer services/
unlock/baseline-251 checks passed on both targets, then repeated before installation.
The iPhone installed/version/process verified 252 once; a second Watch readiness
failure stopped before any direct Watch install. Read-only inventory confirmed
mixed versions 252/251. A scoped reviewed continuation, within the same authorized
252 release, freshly rechecked **both** devices and completed the first/only Watch
install. The original installer and iPhone installation were never replayed.
Original helper hashes, partial receipt and per-device continuation evidence remain.

Both versions/running processes independently verified **252 on 2026-10-05 at
17:23 EDT**. All **18 protected service records** (17 continuous plus the periodic
scheduler), existing Pi panes, Minecraft/gateway/Pi identities, live backend/source/
registry/config/authentication fingerprints and **10-second history cadence** were
preserved. No backend/Pi/Minecraft lifecycle action, uncertain-write retry, device
reboot/unpairing/recovery/data removal, profile/credential/capability/dependency
change or artifact/cache pruning occurred. Unrelated backup edits remain untouched.

Private evidence: `20261005T205448Z-build252-minecraft-service-dedup`, including 254
frozen inputs, sealed archive, rollback-251 reference, tests/audit, readiness evidence,
`deployment/initial-result-stopped.json`, Watch-only authorization/receipt and final
verification. The unsigned validation workspace and all old/failed artifacts remain.
Physical disjoint-list/Crown/VoiceOver acceptance remains owner review.

## Dedicated Minecraft health-card check — build 251

Owner-approved **251** installed once on each allowlisted iPhone and Watch on
**2026-10-05 at 16:42 EDT**; independent final version/running-process checks and
live backend verification passed at **16:43 EDT**. Home now has a separate
**Minecraft** indicator for server/bot evidence; tap it for their two read-only
rows. Services keeps the complete inventory but no longer absorbs Minecraft in its
card category. No new client requests or backend changes were deployed.

Frozen revision 2 passed **176 iPhone tests**, **320 shared Swift cases (3 expected
skips)**, **37 terminal contracts** and both simulator builds from **254 inputs**.
The existing plain-Paste assertion remains the only native exclusion. Two first-
revision legacy-scope landscape/accessibility limits failed; Xcode result collection
then timed out without archive/device writes. Their immutable source/tests/cache
are retained. Minecraft-enabled phone cards now reuse existing denser spacing;
fonts, hit targets and limits were not weakened. The dedicated simulator returned
to Shutdown.

Sealed candidate 251 and exact rollback 250 passed eight bundle signatures,
byte-identical paid-team profiles, unchanged entitlements and source/payload seals.
No rebuild followed sealing. Fresh both-device identity/allowlist, pairing,
compatible developer services, unlock and installed baseline 250 checks passed,
then repeated at the guarded installation boundary. Each app was installed once;
no retry, uninstall, unpairing, reboot or app-data removal occurred.

This was **native-only**: no backend or Minecraft lifecycle action was taken.
All **18 protected service records** (17 continuous plus the periodic scheduler),
existing Pi panes, Minecraft/gateway/Pi identities, backend/source/registry/config/
authentication fingerprints and **10-second history cadence** were preserved.
Final observation: server running/listening; bot process running but disconnected.
Neither was changed to make the new check green. Physical card/detail/Crown/
VoiceOver acceptance remains owner review; listening is not gameplay/public-access
proof. Unrelated backup-project working-tree changes were left untouched.

Private evidence: `20261005T042513Z-build251-minecraft-health-card`, with source
revision 2, signed sealed archive, rollback-250 reference, test/results, audits,
fresh readiness evidence, one-shot deployment result and final verification.
Failed revision 1, prior archives/backend/history backup and all caches remain;
no pruning or portal/credential/capability/dependency changes occurred.

## Minecraft Services lists — build 250

Owner-approved build **250** installed once on each allowlisted iPhone and Watch,
with independent final version/launch/process verification on **2026-10-04 at
23:56 EDT**. On Home, tap **Services** for the complete read-only inventory,
including **Minecraft Server** and **Minecraft JARVIS Bot**. Watch's list uses the
existing Crown overflow viewport. See [dashboard behavior](system-dashboard.md)
and [backend observation/deployment contract](../../jarvisd/docs/minecraft-services.md).

Frozen native validation: **175 iPhone tests**, **311 shared Swift cases (3 expected
skips)**, **37 terminal contracts** and both simulator builds from 254 source inputs.
The existing plain-Paste pixel assertion remains the only native exclusion. The
first compact-layout validation failed its 197.5-pt limit; reviewed source revision
2 reduces compact vertical padding one point per edge and passed. The original
failed source and test evidence remain intact. Candidate 250 and exact rollback
249 each passed all four bundle signature/profile/unchanged-entitlement audits;
byte-identical paid-team profiles, credentials, capabilities and dependency pins
were reused. No portal change or rebuild occurred after payload sealing.

Three initial read-only Watch preflights disconnected without writes. After the
owner confirmed readiness, fresh guarded checks authoritatively established build
249 on both devices. Both-device identity/allowlist, pairing, compatible developer
services, unlock and baseline checks passed again before backend activation and
immediately before each one-shot installation. No install retry, unpairing, reboot,
app-data removal or service restart was performed by the app installer. All 18
protected service records and existing Pi pane/process identities were preserved.

The separately authorized frozen installed-baseline backend passed **820 tests**
and all three isolated SDK gates, then activated at **23:55 EDT**. Its registry
preserves all legacy entries; only jarvisd and its resurrector were cycled, with a
**0.603-second** daemon restart. Configuration/credential fingerprints, history-file
identity and 10-second cadence, 16 unrelated service records and existing Pi panes
were preserved. Paper remained running with its verified Java listener; the bot
remained stopped. Minecraft/world/router configuration was untouched.

Private evidence: native `20261005T032800Z-build250-minecraft-services`, backend
`20261005T032800Z-minecraft-services`; exact signed rollback 249, previous backend
source/plists/registry and consistent history backup remain retained. No cleanup
was performed. Physical Services/Crown/VoiceOver acceptance remains owner review;
process/listener verification is not gameplay, public-access or inference proof.

## Watch wide-pane wrapping — build 249

Owner-approved build **249** was installed once on each allowlisted iPhone and
Watch and independently version/launch/process verified on **2026-10-04 at
16:39 EDT**. See [wide-pane diagnosis, fix and acceptance](watch-terminal-wrapping.md).
The 172-column Session 10 pane had a complete answer after “Ontario”; Watch's
minimum FIT font was clipping it because wrapping still used the full pane width.
Output now wraps at actual Watch cell capacity, with unchanged typography and ANSI
styles. The editor remains cursor-following and unwrapped; Crown history can reach
the oldest wrapped source row. No PTY resize or terminal input is emitted.

**173 iPhone tests, 304 shared tests (3 expected skips), 37 terminal tests and both
simulator builds passed from 252 frozen source inputs.** The pre-existing plain
Paste pixel assertion remains the only native test exclusion. Candidate and exact
rollback **248** passed all four signature/profile/unchanged-entitlement and payload
seal audits. Existing paid-team signing authority and byte-identical profiles were
reused; capabilities, pinned dependencies and backend code are unchanged. No portal
change or rebuild occurred between audit and installation.

An initial read-only Watch preflight timed out before any physical write. One fresh
preflight passed and authoritatively read installed build **248 on both devices**.
Fresh identity/allowlist, pairing, usable compatible developer services, unlock and
baseline checks passed again immediately before installation. Each product received
exactly one install, with independent final version and running-process readbacks.
All **18 protected service records** and existing Pi pane/window/process identities
were preserved. No backend/Pi restart, install retry, uninstall, unpairing, reboot,
app-data removal or credential change occurred. The owner confirmed Session 10
wrapping works; broader Crown/editor/VoiceOver acceptance remains unconfirmed.
The dedicated validation simulator returned to Shutdown.

Private evidence: `20261004T202531Z-build249-watch-wrapping`, including frozen source,
signed sealed archive, exact rollback reference, test logs/result bundle, audit and
one-shot deployment result. Exact rollback 248 and historical evidence remain intact.
Only this session's generated build caches were removed after verification,
reclaiming **2.91 GiB**; candidate/rollback seals and frozen inputs were rechecked.

After the owner confirmed Session 10 works and the fix was committed/pushed,
owner-approved cleanup removed the superseded **244, 245 and 247** archive trees
and deduplicated the initial temporary verification checkout: **340.43 MiB net
allocated space reclaimed**. Every file from that checkout is retained by exact
hash in the frozen build-249 source or its `pre-release-validation/` evidence.
All historical frozen source, audits, manifests/seals, deployment logs and test
results remain. Both current archives' seals, all four signatures each and frozen
source inputs were verified before and after pruning. All 18 protected services
and existing Pi identities were preserved; unrelated backup work was untouched.
Private `stale-artifact-pruning.json` and per-release `primary-archive-pruned.json`
records distinguish removed binaries from retained evidence. No runtime data,
credentials, profiles, active services or signed build-249/build-248 payloads were
removed.

## Named Pi cards — build 248

Owner-approved backend and iPhone deployments are both installed and verified;
see [session-name contract and deployment](pi-session-names.md). Backend release
`20261004T162812Z-pi-session-names` activated at **2026-10-04 12:55 EDT**, with
one 0.557-second daemon restart and the documented watchdog pause/resume.
All 16 unrelated protected service records and existing Pi pane/window/process
identities were preserved. Configuration/credential fingerprints, original
history-file identity and 10-second history cadence are unchanged; exact prior
backend source/plists and a consistent read-only history backup are retained.
Only the name projection, new metadata helper and its focused tests differ from
the exact installed backend baseline. All 795 frozen shipped-backend tests passed;
the operational source candidate separately passed 891 tests.

Signed build **248** installed once on the allowlisted iPhone and independently
version/launch/process verified at **12:58 EDT**, launching the JARVIS tab.
The nine cards display saved names, with unchanged numbers/glyphs/card geometry,
status colours, 80 ms cadence and tap routes. Full names and lifecycle remain
available to VoiceOver. Room Audio controls and phone/Watch Terminal capsules
are unchanged. The live cached API verifies 7 saved names and 3 unnamed New slots.
173 iPhone tests, 301 shared tests (3 expected skips), 37 terminal tests and both
simulator builds passed from frozen source. The known plain-Paste assertion is
still the only excluded native test. All four candidate and exact rollback-247
bundles passed signature/profile/unchanged-entitlement and payload-seal audits;
existing signing authority and byte-identical profiles were reused. No rebuild
occurred after audit. The subsequent app-only install preserved all 18 service
records and Pi identities, and restarted no services itself.

No Pi reload/restart, household device command, direct Watch install/launch,
install retry, uninstallation, unpairing, reboot, app-data removal or credential
change. Watch's last independent device verification remains 245; iOS may sync the
unchanged-source embedded companion. The owner confirmed the physical appearance
looks good; physical VoiceOver acceptance remains unconfirmed. Private native evidence is `20261004T162812Z-build248-session-names`,
including 251 frozen source inputs, signed archive, audit and one-shot deployment
result; pre-release validation remains in `jarvis-session-names.3cdzjb`. The
validation simulator returned to Shutdown and session-created build caches were
removed.

## Larger dashboard glyphs — build 247

Owner-approved build **247** was installed once on the allowlisted iPhone and
independently version/launch/process verified on **2026-10-04 at 11:17 EDT**.
The shared dashboard glyph base size increases from **18 to 22 pt** (22% larger)
for all nine Pi cards and Room Audio. Dynamic Type, card footprints/spacing,
labels, colours, routes, freshness and the 80 ms Running/Compacting cadence are
unchanged. Phone/Watch Terminal capsules and Watch UI source are unchanged;
see [session indicators](session-status-indicators.md#larger-dashboard-glyphs--build-247).

Frozen-source validation passed **169 iPhone tests, 296 shared tests (3 expected
live-test skips), 37 terminal tests and both simulator builds**. The pre-existing
plain-Paste pixel assertion remains excluded. Tests cover the shared 22-point
size, glyph coverage/rendering, real busy animation/off-page stopping and unchanged
58-point normal cards/190-point nine-card grid. The indicator source contract
passed; the dedicated simulator returned to its original shutdown state.

The signed candidate and exact signed rollback **246** each passed four-bundle
signature/profile/unchanged-entitlement audits and payload seals. Existing
paid-team signing authority and all four byte-identical cached profiles were
reused; no portal/provisioning, dependency, credential or capability change.
There was no rebuild between audit and installation.

Fresh identity/allowlist, pairing, compatible developer services, unlock and
installed-baseline-246 checks passed immediately before the sole physical install.
Independent installed-version and running-process readbacks passed, including a
final-version read; launch selected the JARVIS dashboard. All **18 protected
service records** and existing Pi pane/window/process identities were preserved.
No backend/Pi restart, direct Watch install/launch, install retry, uninstallation,
unpairing, reboot or app-data removal occurred. iOS may sync the unchanged-source
embedded companion; Watch's last independent device verification remains build
**245**, not a newly verified Watch update.

Physical 22-point appearance/VoiceOver acceptance awaits owner review. Private
evidence: `20261004T150607Z-build247-larger-glyphs`, including 248 frozen source
inputs/hash manifest, signed/sealed archive, tests/audit, one-shot installer and
`deployment/result.json`. Exact signed build **246** is retained as immediate
rollback; older retained build-245/build-244 archives were not removed.

## Dashboard braille — build 246

Owner-approved build **246** was installed once on the allowlisted iPhone and
independently version/launch/process verified on **2026-10-04 at 10:42 EDT**.
JARVIS's nine session cards and Room Audio now use the Pi-style ten-frame braille
spinner, forward at 80 ms/frame for both Running and Compacting. Static states
use distinct glyphs. Colours, card dimensions/labels/routes, accessibility,
freshness and network cadence are preserved. Phone/Watch Terminal capsules and
Watch UI are unchanged; see [session indicators](session-status-indicators.md).

Frozen-source validation passed **168 iPhone tests, 296 shared tests (3 expected
live-test skips), 37 terminal tests and both simulator builds**. The pre-existing
plain-Paste pixel assertion remains excluded. Real hosted tests verified busy
animation and off-page stopping; font coverage, light/dark rendering and card
footprints passed. The full source/unit verifier passed for the pre-version
candidate. The dedicated simulator returned to its original shutdown state.

The exact signed archive and exact rollback **245** each passed all four bundle
signature/profile/unchanged-entitlement audits. Existing paid-team identity and
profiles, pinned dependencies and capabilities were reused; no portal/provisioning
changes or rebuild between audit and installation. The initial private audit log
predicate omitted XCTest's closing quote; after checking the actual passing test
record, its punctuation was corrected and the unchanged archive passed audit.
No physical writes occurred before the corrected audit passed.

Fresh identity/allowlist, pairing, developer-service, unlock and baseline-245
checks passed immediately before the one-shot iPhone install. Independent installed
version and running-process readbacks passed, including a final-version read.
No install retry, uninstallation, unpairing, reboot, app-data removal or credential
change. All **18 protected service records** and existing Pi pane/window/process
identities were preserved; no backend/Pi restart was issued.

No direct Watch install or launch was issued for this iPhone-only UI change. iOS
may sync the unchanged-source embedded companion; Watch's last independent
version/launch/process verification remains build **245**. A post-install read-only
Watch inventory was unavailable; it does not establish an update or removal.
The owner accepted build 246's indicator appearance; VoiceOver acceptance remains
unconfirmed. Build 247 now supplies the larger 22-point glyphs described above.

Private evidence: `20261004T143234Z-build246-dashboard-braille`, including 248-file
frozen source/hash manifest, exact signed/sealed archive, tests/audits, one-shot
installer and `deployment/result.json`. Exact signed build **245** is retained as
immediate rollback; the older retained build-244 archive was not removed.

## Grey compaction palette — build 245

Owner-approved build **245** was installed once on each allowlisted iPhone and
Watch and independently version/launch/process verified on **2026-10-04 at
09:43 EDT**. Compacting uses exact neutral grey `#8A8A8A`, shared by Home cards
and phone/Watch terminal indicators and mirrored by Pi Desk. Native app motion,
Reduce Motion, other lifecycle colours, routing, freshness and network cadence
are unchanged. Only eight frozen colour/test/version/documentation inputs differ
from deployed 244; no other feature, capability, dependency or credential changed.

**163 iPhone tests, 290 shared tests (3 expected skips), 37 terminal tests and both
simulator builds passed from frozen source.** The sole excluded assertion is the
previously documented plain-Paste pixel test. Candidate and exact build-244 rollback
passed four-bundle signature/profile/unchanged-entitlement audits and payload seals.
The existing paid-team identity/profiles and pinned dependencies were reused;
no portal/provisioning changes or rebuild between audit and installation.

A transient Watch developer-transport disconnect stopped the first read-only
preflight before any physical write; one fresh read-only preflight passed.
Immediately before installation, both targets again passed allowlist/identity,
pairing, usable developer-services, unlock and installed-baseline-244 checks.
Each then received exactly one install. Both versions and running processes were
independently verified, including final-version readbacks. No install retry.

All **18 protected service records** and existing Pi pane/window/process identities
were preserved. No backend/Pi restart, uninstallation, unpairing, reboot, app-data
removal or credential change. The dedicated validation simulator was restored to
its original shutdown state. Physical palette acceptance awaits owner review.

Private evidence: `20261004T132854Z-build245-session-grey`, including frozen
247-file source/hash manifest, exact signed/sealed archive, tests, four-bundle
audit, one-shot installer and `deployment/result.json`. Exact signed build 244
is the rollback for both devices. Session-created simulator/archive build caches
and Swift package scratch output were removed after verification (2.82 GiB).

Subsequent owner-requested cleanup removed **11 superseded signed archive trees**
from builds 231–243, freeing another **1.20 GiB**. Only deployed build **245** and
immediate rollback **244** retain signed archives; both payload seals and all four
bundle signatures were reverified after cleanup. Every historical frozen source,
audit, payload manifest/seal, deployment record, test log and result bundle remains,
with private per-release pruning records. Active signing status/config had no
references to the removed payloads. Historical entries below describe recovery
retention at their original deployment time, not current archive availability.
See [shared session colours](session-status-indicators.md).

## Orange compaction palette — build 244

Owner-approved build **244** was installed once on each allowlisted iPhone and
Watch and independently version/launch/process verified on **2026-10-03 at
23:32 EDT**. That release uses exact orange `#FF7A00` for Compacting, matching
Pi Desk at deployment time and separating it from New cyan. Build 245 now replaces
that palette with neutral grey `#8A8A8A`; see the verified deployment above. Native app motion,
other lifecycle colours, layout, routing, freshness and polling are unchanged.
Previously checked-in notification copy/comment clarifications accompany the
release; no additional notification-routing behavior or capability was added.

**163 iPhone tests, 290 shared tests (3 expected skips), 37 terminal tests and both
simulator builds passed from frozen source.** Only the previously documented plain
Paste pixel test was excluded. The exact signed archive and exact build-243
rollback passed all four bundle/signature/profile/entitlement/dependency audits.
Existing paid-team identity/profiles and feature flags were retained; dependencies,
credentials and entitlements were not changed. The audited archive was not rebuilt
between audit and installation.

Fresh device allowlist/identity, pairing, developer-service, lock-state and
installed-baseline-243 checks passed before the first physical write. The Watch's
initial connecting transport reported unknown developer mode; bounded read-only
checks subsequently verified enabled mode and a compatible DDI. No device writes
occurred during that connection check. Each device later received exactly one
installation and its installed version and running process were read back
independently, including final-version checks.

All **16 active PIDs across 17 protected service records** and existing Pi
pane/window/process identities were preserved. No backend service or Pi restart, uninstallation, unpairing, reboot,
app-data removal or credential change. The isolated validation simulator was
returned to its previous shutdown state. Physical palette acceptance awaits owner
review; an installed-version/launch check does not itself prove perceived colour.

Private evidence: `20261004T032028Z-build244-session-orange`, including frozen
source/hash manifest, test results, exact signed archive, payload seal, four-bundle
audit, one-shot deployment helper and `deployment/result.json`. Exact signed build
243 remains retained as rollback for both devices. Owner-requested cleanup removed
approximately 3.1 GiB of session-created build caches, temporary palette/test
checkouts and local/remote Pi Desk staging. Exact deployed/rollback archives,
frozen source/manifests, audits, test results and Pi Desk rollback backups remain;
both archive seals/signatures and frozen inputs verify after cleanup. See
[shared session colours](session-status-indicators.md).

## Balanced Settings grid — build 243

Owner-approved build **243** was installed once on the allowlisted iPhone and
independently version/launch/process verified on **2026-10-02 at 16:06 EDT**.
It replaces build 242's uneven inline Settings cards with four equal Liquid Glass
summary cards, one full-width Diagnostics & Maintenance card, and separate glass
editors. The overview retains the Alerts toggle; passwords load into editing state
only on the iPhone Terminal detail page. Existing safety confirmations remain.

**163 iPhone tests passed from frozen release source**, excluding only the previously
documented plain-Paste pixel test. The populated native fixture measured 685.5 pt
within its 765 pt tab viewport. Equal card bounds, accessibility expansion,
editor navigation/back, invalid-save publication and toggle-without-navigation passed.
Candidate and exact build-242 rollback archives passed four-bundle signature,
profile, entitlement and pinned-dependency audits. Shared/backend evidence remains
retained from previous releases and is not claimed as a new run.

Fresh identity, pairing, developer-services, lock-state and baseline-242 checks
passed before the single install. Final readbacks verified build 243 and its running
process; launch requested Settings. All 18 protected service PIDs and existing Pi
pane identities were preserved. No backend/Pi restart or direct Watch install was
issued. iOS may sync the embedded unchanged-source Watch companion; Watch's last
independent version verification remains build 241. Physical layout, keyboard and
VoiceOver acceptance awaits owner review.

Private evidence: `20261002T200255Z-build243-balanced-settings`, including
`deployment/result.json`. The exact signed build-242 rollback, frozen source,
manifests, test results and deployment evidence are retained.

## Inline iPhone Settings — build 242

Owner-approved build **242** was installed once on the allowlisted iPhone and
independently version/launch/process verified on **2026-10-02 at 15:40 EDT**.
Six inline Liquid Glass cards replace the four Settings destinations: Connection,
Diagnostics, iPhone Terminal, Watch Terminal, Maintenance and Notifications.
Options and technical information remain visible without opening cards; no card
scrolls internally. Compact portrait fixtures fit above the tab bar; larger text,
long errors and the keyboard may use page overflow. Safety confirmations remain.

**160 iPhone tests passed from frozen release source**, with the previously
recorded plain-Paste pixel test excluded. The native-control fixture measured
726.5 pt of populated content in the actual 765 pt tab viewport and mounted all
six text fields. Accessibility expansion, long values and failed-save error
publication also passed. The signed archive and exact build-241 rollback passed
four-bundle signature/profile/entitlement/dependency audits; sealed artifacts were
rechecked before and after installation. Shared (289, 3 expected skips) and backend
(37) evidence is retained from previous releases, not represented as new test runs.

Fresh identity, pairing, developer-services, lock-state and installed-baseline
checks passed before the sole iPhone install. Launch requested Settings. All
18 protected service PIDs and existing Pi panes were preserved; no backend service
or Pi session restarted. Credentials, app data, entitlements and dependency locks
were not changed. No direct Watch installation was issued; the iPhone package
contains the unchanged-source companion, which iOS may transfer automatically.
Watch's last independent device version verification remains build 241.
Owner review subsequently rejected the uneven card sizes. Build 243 now supplies
a balanced four-card summary grid with separate editors;
see [the replacement layout](navigation-and-home.md#balanced-settings-grid--build-243).
Keyboard and VoiceOver acceptance remain unconfirmed.

Private evidence: `20261002T193649Z-build242-inline-settings`, including
`deployment/result.json`. Exact signed build 241 and older recovery evidence remain
retained. Frozen source manifests record the release inputs independently of git HEAD.

## Matching swipe animation — build 241

Build 241, installed and independently version/launch/process verified on both
physical devices at **2026-10-02 13:23 EDT**, adds a shared 300 ms directional slide/fade:
horizontal phone tab swipes and vertical Watch page swipes. Page order, device-card
locations, Terminal session gestures and notification/TLS fixes are preserved.
Reduce Motion disables the transition; backgrounding and interrupted routes do
not strand a phone overlay. The native tab bar, tab controllers and delegates
are retained, with memory-only snapshots shielding moving content taps. Watch
also shields controls until its page animation completes.

155 iPhone tests passed, including six real-window animation/lifecycle tests;
289 shared tests completed with 3 expected skips. Both simulator builds and the
four-bundle signing/profile/entitlement/dependency audit passed. The existing plain
Paste pixel test exclusion remains. Terminal code is unchanged; its build-240
test evidence is retained, not represented as a new backend test run.

**Installation completed:** the first Watch preflight disconnected before any
device write. After the owner woke/unlocked the devices, fresh identity, developer
service, lock-state and baseline checks passed. Each device received exactly one
installation, with independent final version and running-process verification.
All 18 protected service PIDs and existing Pi pane identities were preserved.
Build 240 is the exact retained rollback. No backend service or Pi session restarted.
Physical swipe feel and accessibility acceptance remain pending owner review.

Private evidence: `20261002T171632Z-build241-page-motion`.

## Watch layout restoration — build 240

Owner-approved build **240** was installed once on both devices and independently
version/launch/process verified on **2026-10-02 at 12:39 EDT**. Watch restores
**Home → Terminal → Plugs → JARVIS → Jobs**. Home is health-only; Plugs has its own
grid; purifier returns above Codex/oMLX, with its entry refresh on JARVIS.
The iPhone UI and build-239 notification/TLS fixes are unchanged.

149 iPhone tests passed, 285 shared tests completed with 3 expected skips, both
simulator builds passed, and all 37 terminal tests passed from frozen release
source. The existing plain Paste pixel exclusion remains. Earlier reused-workspace
backend runs hit a sampler timing assertion; no backend code was changed.
Signed candidate and exact build-239 rollback archives passed four-bundle audits
with unchanged entitlements and dependency lock.

**Post-check caveat:** all 18 protected service PIDs were unchanged, but Pi 4's
process changed during the install window (12:39:31 EDT), retaining tmux window
and pane IDs. The other nine pane processes were unchanged; all ten slots remain.
The installer stopped at its preservation assertion after both installs and final
version readbacks had succeeded. No install was retried and no backend restart was
issued by this deployment. The owner subsequently acknowledged that they might
have restarted Pi 4 and requested no further investigation. This closes the
follow-up without claiming the original pane-process preservation check passed.
Physical Watch swipe/Crown acceptance remains pending.

Private evidence: `20261002T163716Z-build240-watch-layout`, including the original
`deployment/result.json` exception and the follow-up review. Build 239 remains the
exact rollback; the older rollback artifacts were not modified.

## Navigation and terminal recovery — build 239

Build **239** was installed once on each allowlisted iPhone and Watch and
independently version/launch/process verified on **2026-10-02 at 12:15 EDT**.
It includes the new JARVIS/Home/Terminal grouping, phone tab swipes and a shared
completion-notification repeat-tap fix. A separately owner-approved terminald
update moves TLS handshakes off the listener and adds a five-second deadline.

The signed four-bundle archive passed its audit; 149 iOS tests, 285 package tests
(3 expected skips), and 37 backend tests passed. The previously documented plain
Paste pixel test was excluded. Both simulator builds passed. No credential,
entitlement, dependency-lock or Pi session identity changes. Readback confirms
both devices run 239; physical gesture/notification acceptance remains pending.

The previous installed version was development build 127. Its original binaries
had been cleaned up, so its rollback was reconstructed from pre-change source and
labelled accordingly; archived build 237 also remains intact. Build 238 was prepared
but never installed. See [full recovery and deployment record](terminal-recovery-and-notification-taps.md).
Private evidence: `20261002T160824Z-build239-navigation-recovery`.

## History cadence compatibility — build 237

Owner-approved build **237** was installed and version/process verified on both
iPhone and Watch on 2026-09-30 EDT. It accepts both 10-second and legacy 60-second
history sampling while preserving all bucket, freshness, coverage and schema
validation. Build 236's strict 60-second check rejected the new backend response
as unavailable; backend-only validation had missed this client contract.

The isolated candidate passed **266 package tests** (3 skipped, zero failures)
and **62 iOS tests**. Its exact Swift validator also accepted live `1h`/`24h`/`7d`
responses for both phone and Watch series. Home and the System layout are unchanged;
only validation and cadence-neutral explanatory text changed. Signed payload,
profiles, entitlements and source were audited; build 236 is retained as rollback
but cannot display history from a 10-second backend. The owner subsequently
confirmed the updated UI looks good. No backend/services were restarted by this app deployment.

Evidence: private signing-renewal artifact
`20261001T033129Z-build237-history-compat`, including `deployment/result.json`
and `live-contract-check.log`. Future history API changes must be validated through
the shipping native decoder, not only backend tests.

## Prerequisites

- A compatible Mac/Xcode toolchain, XcodeGen, Python, Node, and the project's resolved dependencies.
- Xcode's optional Metal toolchain for the SwiftTerm renderer, if not already installed.
- Configured Pi and host services for live integration. You can read source and run isolated tests without controlling the live system.
- Apple signing configured for the intended build, and owner-approved devices for installation.

Start with the repository's [runtime guide](../../docs/runtime-guide.md) and [rebuild instructions](../../../../.pi/docs/REBUILD_FROM_SCRATCH.md). Prefer an isolated development checkout so project generation and test artifacts cannot disrupt the live workspace.

## Verification

For backend-only changes, use `../jarvisd/verify.sh` from the app directory.
It isolates daemon configuration and event/log storage without building or
installing the apps. See [shared backend operations](../../jarvisd/README.md).

From `projects/operation-jarvis/jarvis-app/` in the isolated checkout:

```bash
./scripts/verify-jarvis-app.sh
```

The verifier regenerates the Xcode project, checks locked dependencies, runs Python/Node/Swift tests and source/asset checks, and builds iOS/watchOS simulator apps. It writes build artifacts and may need configured simulator destinations. It is not a read-only health check; the documentation review did not run it.

The `JARVIS_RUN_IOS_TESTS=1` flag enables additional iOS testing; `JARVIS_IOS_TEST_DESTINATION` can select the intended isolated simulator. Live integration uses a separate `JARVIS_LIVE_TESTS=1` opt-in and requires explicit permission to access the configured host. Do not enable live tests merely to review documentation.

Useful review-only checks from the repository root:

```bash
git diff --check
git status --short
```

These check formatting and changed files, not runtime behavior. Test the simulator build, audit the signed archive, and check the app on its intended devices separately.

## Signing and deployment

1. Record the source commit, dependency locks, approved feature flags, and intended version. Check the installed app directly rather than guessing from `project.yml` or an old README.
2. Test in isolation. Preserve existing conversations, session identities, private configuration, credentials, and rollback records.
3. Obtain approval for Apple portal changes, signing, service updates, and installation on the allowlisted devices.
4. Audit the archive's bundle layout, signatures, entitlements, provisioning profiles, embedded Watch app, and exclusion of private files.
5. Keep that exact archive. Do not rebuild between audit and installation.
6. Install only the audited products on the approved devices. Check gestures, Siri, attachments, and notifications on the devices; a successful build or launch does not test those behaviors.
7. Keep the exact rollback build and a private record of what was installed.

Older documents mix Personal Team/free provisioning and paid-program signing. Do not run the retained free-signing helper by default or assume an old Team ID, device identity, or profile applies today.

Detailed retained procedures:

- [Packaging and signing history](development-history.md#7-companion-identity-embedding-and-signing)
- [Archive, verification, and export history](development-history.md#8-verification-archive-and-export)
- [Free-profile deployment history](development-history.md#9-canonical-free-profile-deployment)
- [Script descriptions](../scripts/README.md)

## Protect the live terminal and services

- Do not kill, resize, replace, or select a different tmux/Pi session as a side effect of documentation, app builds, or unrelated service work.
- Do not reload Pi extensions, start new slots, install LaunchAgents, or restart `jarvisd`, `terminald`, room audio, or the scheduler without the corresponding owner-approved plan.
- Use exact current session identities and fresh authoritative evidence, not historical PIDs or whichever conversation was most recently used.
- Never replay uncertain terminal input or hardware commands. Check state through the intended read-only path and leave uncertain delivery explicit.
- Preserve conversations and new slots during rollback; rolling back an app is not permission to delete runtime history.

## Notifications

Before enabling or testing notifications, obtain approval to request device consent, access provider keys, and send alerts. Check signing capabilities, each device's opt-in and registration, provider settings, payload privacy, and host activation. Do not send old notifications as a backfill or retry a delivery whose outcome is unknown.

Notification privacy contracts changed across historical builds. Read the [architecture summary](architecture.md#notifications-and-privacy) and the [implementation record](implementation-history.md#native-iphone-and-apple-watch-apns-scheduled-job-notifications), including later addenda, rather than adopting the earliest plan.

## Siri phrase troubleshooting

The app advertises **“Hey JARVIS”** through its built-in App Shortcut, **Talk to JARVIS**. A personal shortcut is not required. Activate Siri first (for example, hold the iPhone side button or Watch Digital Crown), then say the phrase; JARVIS does not replace Apple's Siri wake phrase.

If Siri answers with its built-in “Mr Stark” joke rather than asking for a prompt:

1. On iPhone, open **Shortcuts**, find **JARVIS** in the app shortcuts, tap its heading, then the **ⓘ** information button.
2. Check **Siri / Use in Siri**. Enable it if disabled. Its exact label can vary with the OS version. An app's packaged phrase metadata does not prove this user-controlled setting is enabled.
3. Activate Siri and say **“Hey JARVIS.”** For a routing-only test, cancel after the prompt question; do not supply a test prompt that would consume an unused New session.
4. Test Watch separately when it is available. An iPhone success does not establish Watch registration or end-to-end prompt delivery.

On 2026-09-12, the owner found this Siri toggle disabled and confirmed that enabling it restored the iPhone phrase. No source fix, rebuild, personal shortcut or Siri reset was needed. Watch recovery was not confirmed. If the setting is already enabled or JARVIS is missing from the catalogue, investigate that device's registration and permissions before changing code or resetting Siri.

Phrase recognition and terminal admission are separate checks. The existing prompt action still submits at most once to an eligible unused New session, or refuses when none is available. Never reload/reset a Pi session or retry an uncertain submission merely to troubleshoot phrase recognition.

## Diagnostics and recovery

Start with read-only checks to narrow down the problem: connection trust, endpoint availability, compatible versions, signing, Watch registration, or app behavior. Do not bypass host-key or certificate checks, or broaden network access, to get past an error.

Retained references:

- [Diagnostics and non-destructive recovery](development-history.md#10-device-diagnostics-and-non-destructive-recovery)
- [Physical validation and release procedure](development-history.md#11-physical-validation-and-release-procedure)
- [Attachment rollback and compatibility](implementation-history.md#compatibility-and-rollback)

Never erase, unpair, uninstall, reboot, or target a device outside the approved allowlist as an automatic recovery action. Keep device logs, provisioning output, setup codes, archives, private paths, and unreviewed screenshots out of public commits.
