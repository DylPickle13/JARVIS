# Pre-rendered announcement banks

Implementation is **opt-in**. The owner approved all 84 texts and the measured
recording lengths, including the 38 initially flagged clips, for staged deployment.
The current 26 texts in
`phrase_catalogue.json` match the owner-approved `PHRASE-BANKS-DRAFT.md`:
1 wake ("Yes sir?"), 1 processing ("Generating your response, sir.", also used for
steering), 12 arrival, 12 departure. Arrival and departure cycles are entirely dry
humour. The other 46 wake/processing variations were retired on 2026-12-18. Arrival v2 retains stable IDs (including historical `straight`
IDs) to preserve shuffle progress. This is not
live model-generated wording. Fixed errors and ordinary responses are excluded.

## Arrival/departure v5 wording (bundle v7)

On 2026-12-21 the owner approved twelve new dry-humour arrival lines and twelve
new dry-humour doorbell farewells (same room-return and no-vehicle/destination/
weather/security rules; no joke reused from earlier sets) and declined an audition.
`approved-v7-qwen3-clone` voices only those 24 texts, with the same clone model and
reference; the two wake/processing clips are copied unchanged from v6. Stable IDs
are unchanged, so `migrate_catalogue_text.py` rebound both bags, keeping their
progress and every claim.

The first render had six clips over the v6 ceilings and three Apple Speech
mismatches ("adult, sir" slurred, "sand" heard as "Sam", "merge" as "merged").
Those eight were re-taken with unchanged text, voice, speed and settings (at most
ten takes each), keeping the longest take that fitted its ceiling, transcribed
exactly and did not clip. Limits were not raised: wake 0.56 s, processing 2.00 s,
arrival 3.28 s (clips 2.00–3.28 s), departure 3.12 s (1.76–3.12 s) under the
4.5-second hard cap. All 24 new clips transcribe to their text. Not auditioned;
no household audio was played. Both room servers and the farewell pin use v7;
v6 was deleted at the owner's request.

Deployment verified: both room servers report the v7 manifest with zero selection
failures and their listeners online; only the two room-server processes restarted
(clients, wake, Session 10 and the clone daemon kept their PIDs). The farewell
watcher was paused only for the migration and pin swap, and returned to observing
with 12 validated clips, no pending attempt or fault. All 63 claims and both bags'
progress were preserved. At the owner's request no rollback was kept: the v6
bundle, the pre-deployment snapshot and the 2026-12-18 selector backup were deleted.

## Live wake/processing only (v6)

On 2026-12-18 the owner asked to delete every wake/processing recording except
the two live lines. `approved-v6-qwen3-clone` holds 26 clips copied unchanged
from v5 (the owner had been given every v5 clip to listen to). The catalogue,
`COUNTS` and `STYLE_COUNTS` now have one `straight` line each for wake and
processing. `migrate_live_acks_only.py` rebound the arrival/departure bags
(progress kept), dropped the wake/processing bags and kept all 61 claims, with
the farewell watcher paused (SIGSTOP/SIGCONT) and a private selector backup
taken first. Both room servers and the farewell pin use v6; v5 was deleted.
Approved ceilings: wake 0.56 s, processing 2.00 s, arrival 3.28 s, departure 3.12 s.

## Clone voice v5 approval

On 2026-12-18 the owner instructed that Piper be removed entirely and every
pre-recorded line be voiced by the Qwen3-TTS JARVIS clone. `approved-v5-qwen3-clone`
re-renders all 72 catalogue texts unchanged (same IDs, so shuffle progress and
claims carry over without migration). Approval ran `approve_phrase_bank.py` with
that instruction as its basis; the clips were **not auditioned**. Automated checks:
72/72 transcribed to their text by Apple Speech (two differed only in hyphenation),
no clipping. Measured ceilings: wake 2.80 s, processing 2.88 s, arrival 3.28 s,
departure 3.12 s (within the 4.5 s hard cap). Wake/processing stay pinned to their
`straight-01` lines. Both room servers and the farewell pin used this bundle until v6;
the departure legacy `phrase.wav`/`phrase.json` were re-rendered in the clone voice.
The Piper-era `approved-v4` bundle, the doorbell's `previous-phrase.wav`/`.json`
and terminald's cached Watch speech WAVs were deleted at the owner's request.

## Arrival/departure v4 approval

The owner approved twelve new dry-humour arrival lines and twelve new dry-humour
doorbell farewells, following the v3 room-return and no-weather/no-vehicle/
no-destination rules. Stable IDs are unchanged; only text and audio change.
Arrival clips span **2.241–3.030 s** under the unchanged 3.379 s ceiling;
departure clips span **2.159–3.065 s** under the unchanged 3.367 s ceiling and
4.5 s hard cap. No clipping. Wake/processing recordings, settings, padding and
limits are unchanged (and remain pinned to their originals via
`JARVIS_ROOM_PHRASE_BANK_FIXED_EVENTS`). Deployed with the same text-only
migration as v3. No test audio was played.

## Arrival/departure v3 approval

The owner approved twelve new dry-humour arrival lines and twelve new dry-humour
doorbell farewells (with six owner-approved swaps that keep the arrival
room-return and farewell no-weather/no-vehicle rules). Stable IDs are unchanged;
only text and audio change. Arrival clips span **2.438–3.100 s** under the
unchanged 3.379 s ceiling; departure clips span **1.962–2.926 s** under the
unchanged 3.367 s ceiling and 4.5 s hard cap. Wake/processing recordings,
settings, padding and limits are unchanged. No test audio was played.

`render_arrival_update.py` now accepts repeated `--proposal` files to stage both
events in one bundle. `migrate_catalogue_text.py` is the explicit offline
text-only migration: identical event/ID/style membership, rebinds each bag's
catalogue hash, and preserves remaining/last progress and all claims.

Deployment verified: consumers paused while idle with a private rollback snapshot;
the text-only migration rebound 4 bags and preserved all 45 claims; both room
servers report the `approved-v3` manifest with zero selection failures, both
listeners returned online, Session 10 remained intact, and the farewell watcher
returned to observing with 12 validated clips and no pending attempt or fault.
No household audio was played for testing.

## Arrival v2 approval

The owner approved twelve all-humour arrival replacements and a **3.379-second**
raw arrival ceiling. The other 72 recordings, voice settings, padding, and other
limits remain unchanged. No audition or physical playback is claimed. Deployment
must pause all catalogue consumers, preserve claims and remaining/last IDs, and
transactionally migrate existing bag catalogue hashes after validating both
catalogues have identical event/ID membership. Never reset selection history.
The shared farewell pin also moves to the new bundle without changing its audio.
Legacy non-bank arrival text remains the original rollback greeting.

## Departure v2 approval

The owner approved twelve humorous farewells replacing the previous 24, within
its unchanged **4.5-second hard raw-audio cap**. The rendered clips span
**2.171–3.367 seconds**; the reviewed bundle ceiling is **3.367 seconds**.
Other 60 recordings, settings, volume, padding, admission gates, identity checks,
attempt journals, expiry and unknown-outcome latches are unchanged. No test audio.
The original legacy farewell WAV remains untouched.

The reviewed migration retires `departure-dry-01` through `departure-dry-12`,
filters only those IDs from the remaining bag, and maps a retired last ID to its
retained `departure-straight` ordinal for conservative boundary-repeat suppression.
It preserves all claims and all other event progress. Original state is backed up.
`migrate_departure_v2.py` is explicit offline maintenance, never an automatic retry.
All catalogue consumers must be paused during migration and pin replacement.

Deployment verified: 37 offline bank/integration/migration tests passed; both room
listeners returned online with the new manifest, Session 10 remained intact, and
the farewell watcher returned to observing without a pending attempt or fault.
All 83 existing claims were preserved. No household audio was played for testing.

## Assets and selection

- `render_phrase_banks.py` renders through the running JARVIS voice-clone daemon
  (it refuses a daemon whose model/sample rate differ from the configuration). It
  does not initialize a voice session, download, play audio, change runtime
  configuration, or restart a service. Output must be a new directory.
- Raw WAVs have no route padding. Manifest entries bind stable ID, exact approved
  text, WAV SHA-256, duration, format, quality checks, and voice-settings fingerprint
  (backend, clone model, voice label, sample rate). The clone model and reference-clip
  hash are recorded as provenance (`clone`).
- A bundle is usable only with an exact manifest hash, `reviewed: true`, all expected
  entries, valid private files, and per-event duration limits. Room voice settings
  must match the render settings. A corrupt/missing enabled bundle fails startup;
  departure validation fails before playback. No live synthesis fallback.
- Room servers preload validated audio and padded base64. Wake padding and ordinary
  room padding retain their existing separate settings. Sync/steering paths receive
  disposable raw WAV copies, never master paths; existing playback adds its padding.
- `phrase_banks.Selector` uses a shared private SQLite DB at
  `~/Library/Application Support/JARVIS/phrase-banks/selection.sqlite3`.
  SQLite transactions reserve entries durably before dispatch; no new daemon.
- Each bank is shuffled without replacement. The next cycle cannot begin with the
  previous cycle's final ID. No forced straight/dry alternation. Both rooms share
  progress, and restart does not reset it. Finite banks eventually recycle.
- Event keys suppress duplicate dispatch; claims are retained for seven days. Event
  IDs must be fresh random IDs, never intentionally reused. Cancellation/uncertain
  delivery may consume an entry; the ratio applies to *reservations*, not guaranteed
  audible output. Claims and cycle progress commit together.
- A 25 ms SQLite lock-wait bound is not a total I/O latency guarantee. Selection
  storage errors suppress that announcement, with a room health failure counter.
  This deliberately prefers silence to a potentially repeated canonical fallback.
  Original lines remain the explicit rollback behavior, not an uncertainty retry.
- Catalogue changes require a reviewed state migration. Never clear state as an
  automatic recovery mechanism. There is no automatic retry on corruption/contention.

## Room integration

Disabled by default. An approved deployment supplies both:

```dotenv
JARVIS_ROOM_PHRASE_BANK_DIR=/absolute/path/to/reviewed/private/bundle
JARVIS_ROOM_PHRASE_BANK_SHA256=<SHA-256 of exact manifest.json bytes>
```

Optional, installation-local: pin wake and/or processing to their original
`straight-01` recordings (`voice_lines.py` defaults) while arrival keeps rotating:

```dotenv
JARVIS_ROOM_PHRASE_BANK_FIXED_EVENTS=wake,processing
```

Fixed events still claim request keys (duplicates stay silent) but never advance or
reset their shuffled bag, so removing the setting resumes the existing cycle. Only
`wake` and `processing` are accepted; anything else fails bank startup closed.

These settings are installation-local; they are never enabled by source checkout alone.
`/health` exposes `phraseBanks` with configuration, counts, manifest hash, selection
failure count and whether processing has an override. Status/warm-up do not select.

Existing switches still apply. Disabled or blank processing text stays silent;
a custom noncanonical processing override retains its existing synthesis path and
**opts out** of processing-bank variation (including steering). The no-live-synthesis
promise applies to bank-selected announcements, not deliberately retained custom
text or ordinary answers. Disabled arrivals do not affect wake acknowledgements.

Wake selection follows verification; rejected/cancelled/duplicate wakes do not
advance a bank. Async processing selection follows job reservation and cancellation
checks. A second cancellation check suppresses audio if stop races selection.
Steering checks generation/cancellation both before and after preparing its copy.

Arrival keeps the existing owner-authorized request, idle-client admission,
at-most-once notice, cancellation and timeout behavior. The client sends its unique
arrival turn as `x-jarvis-arrival-id` to `/arrival-audio`; bank-enabled servers require
this ID. Update the client before enabling the server bank. No automatic HTTP retry.
Legacy connection `/greeting` remains silent. Startup, reconnect, quick-return and
time-of-day greetings remain removed. Watch/operator speech is not randomized.

## Protected farewell integration

Separate opt-in: a private (0600) `phrase-bank.json` under the existing departure
runtime root, with exactly:

```json
{"version": 1, "bundle": "/absolute/path/to/reviewed/private/bundle", "manifest_sha256": "<exact manifest SHA-256>"}
```

**Do not create this file until deployment is separately approved.** Its absence
keeps the original exact `runtime.PHRASE` / `phrase.wav` / `phrase.json` validation.
`phrase_bank_configured` in departure status only reports the pin file's existence;
it does not certify the bundle or physical delivery. The legacy `phrase` status
field continues to describe the rollback/default phrase.

The worker still accepts only `attempt` and `expires`, never caller-provided text,
phrase IDs, URLs, or audio paths. It selects only after checking the existing
pending journal, enabled/fault state, proof and device binding. The selected clip
and manifest hash are durably recorded against that attempt in
`phrase-selection.json`. Repeated worker attempts cannot reserve another clip.

Bundle validation preserves a **hard 4.5-second raw farewell limit**, even if a
manifest requests a larger duration. Validated in-memory bytes are copied into the
existing private scratch directory. The original identity checks, hub/device locks,
volume, doorbell padding, onset deadline, one-shot playback and unknown-outcome
latch remain authoritative. Broken enabled banks do not silently fall back.
Loading/selection time counts against the existing expiry; no deadline extension.

## Build, review, deploy

From the repository root, offline rendering (no playback):

```sh
HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 \
  projects/operation-jarvis/.venv/bin/python \
  projects/operation-jarvis/voice/render_phrase_banks.py \
  --output "$HOME/Library/Application Support/JARVIS/phrase-banks/NEW-STAGING-DIRECTORY"
```

The builder writes `manifest.json` with `reviewed: false` and a separate
`duration-report.json`. Its provisional tolerance is a canonical same-settings
render plus the larger of 0.5 seconds or 25%; departure is also capped at 4.5 seconds.
These tolerances are review aids, **not owner-approved expanded duration budgets**.
Do not shorten text, change speed, drop candidates (breaking balance), or widen
limits automatically. Resolve flagged durations with the owner first.

Automated checks detect malformed/truncated WAV containers, empty/silent output
and hard sample clipping. They do not establish pronunciation, naturalness,
phonetic truncation, live cached-clip equivalence or physical audibility. Review
playback requires separate permission; no diagnostic household audio is automatic.

Only after approval: finalize the duration limits and review marker, validate the
bundle against each consumer's effective configuration, pin the final manifest
hash, and publish the source-only change before activation. WAVs/manifests/state
stay outside Git. Health checks must be read-only, not test announcements.

Roll out rooms first while idle, preserving Session 10/history/shared wake. Activate
farewell separately after validating assets and pending/fault state. Never clear a
pending attempt or fault to enable a bank. Rollback removes the room opt-in settings
and, separately, the farewell pin under an approved maintenance window; preserve
selector history, protected legacy recording/metadata, journal and latches.

## Offline tests

New tests cover catalogue balance, asset integrity, settings/review pins, malformed
WAVs, duration caps, permission/symlink checks, cycle boundaries, persistence,
thread/process concurrency, duplicates, bounded contention, silent warm-up/status,
room switches, matching text/audio, disposable copies, steering cancellation,
arrival deduplication and protected farewell proof/deadline/unknown outcomes.
All inference, sessions and household playback in integration tests are mocked.
`test_migrate_live_acks_only.py` covers the v6 selector migration; `test_phrase_banks.py`
`ApprovalTests` cover `approve_phrase_bank.py`.

## Original 84-clip implementation validation result (historical)

- **331 offline tests passed:** 56 voice, 163 room-audio, 112 departure (39 new
  regressions above the prior 292). `git diff --check` passed.
- All **84 WAVs rendered** with unchanged effective voice settings, cached models
  only, and no playback. The original `staging-84-v1` bundle retains its unreviewed
  build record. An independently validated `approved-84-v1` copy under
  `~/Library/Application Support/JARVIS/phrase-banks/` records owner approval.
- All files passed format/frame-count checks; no silent outputs or hard sample
  clipping were detected. No farewell exceeded its protected 4.5-second cap.
- 500 uncontended synthetic offline reservations measured **0.340 ms median,
  0.518 ms p95, 1.862 ms maximum** on this Mac. These exclude rendering, startup,
  network, audio device wake-up and physical playback; they are not an SLA.

| Bank | Default raw render | Candidate raw range | Provisional limit | Flagged |
| --- | ---: | ---: | ---: | ---: |
| Wake | 0.673 s | 0.673–2.380 s | 1.173 s | 19 / 24 |
| Processing | 1.730 s | 0.952–2.543 s | 2.230 s | 6 / 24 |
| Arrival | 1.161 s | 0.952–2.415 s | 1.661 s | 5 / 12 |
| Departure | 1.289 s | 0.987–2.763 s | 1.789 s | 8 / 24 |

The existing protected farewell metadata reports **1.265 s**, close to the new
1.289-second canonical render. The room baselines above are fresh same-settings
renders, **not measurements of the currently cached live room clips**. Piper's
stochastic voice settings can vary duration slightly between renders.

**Owner decision: approved.** Keep all 84 recordings unchanged, including the 38
provisional duration flags. The approved bundle's raw duration ceilings are rounded
up to the next millisecond from the existing maximum in each bank: wake **2.381 s**,
processing **2.543 s**, arrival **2.415 s**, departure **2.764 s**. The independent
hard farewell cap remains 4.5 seconds. No wording, speed, volume or padding changes.

Approval covers the reported durations and wording, not a claim of audio audition
or physical playback verification. Publication must precede activation. Roll out
the two room endpoints first and the farewell pin separately, retaining Session 10,
its history, shared wake, and all pending/fault latches. No test announcements.
