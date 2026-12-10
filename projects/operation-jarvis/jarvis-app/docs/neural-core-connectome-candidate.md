# Neural Core Connectome candidate

Status: **installed as build 272 on iPhone and Watch** (see [operations](operations.md#neural-core-connectome--build-272-installed-on-both-devices)); physical acceptance remains owner review. Source: `feat/neural-core-connectome`, verified against main `8b78696`.

## Owner decisions

From five rendered directions the owner selected **Connectome**, with these choices:

- **Palette:** the original silver-white, exactly as before. Amber was chosen first, then withdrawn: "keep the color of everything the exact same as it was before". Only the shipping monochrome values are used (white, 0.98, 0.80, 0.62), and the purple in-app title is unchanged.
- **Telemetry:** none shown. The Codex quota ring and the four plug anchors are removed.
- **VoiceOver:** speaks no status. The label is a fixed "JARVIS Neural Core"; the tap hints are unchanged.
- **Watch:** the same design as iPhone. A lighter Watch variant was permitted but not needed so far (see the weight comparison).
- **In-app header:** follows the widget.

## What changed

The Cathedral C2 artwork is replaced by a neural lattice on a true sphere:

- **Shell:** 119 neurons with sevenfold symmetry. It turns one symmetry step (51.4°) per two-second loop, so the motion reads as continuous rotation and still closes exactly. A 30-neuron kernel inside turns the other way.
- **Heart:** a white-hot nucleus beating twice per loop, a shockwave on each beat, and the ring-and-arc iris carried over from the previous core.
- **Dendrites:** 14 fibres per side with forks and twigs. Impulses travel toward the core on the left and away from it on the right.
- **Layers:** dendrites and bloom are the hoisted background, the glass limb is the hoisted foreground, and everything that moves is the per-scene layer.

Sources: `WidgetShared/NeuralCoreConnectome.swift` (layers and palette) and `WidgetShared/NeuralCoreConnectomeGeometry.swift` (lattice, camera, fibres, batching) replace `NeuralCoreC2Decoration.swift`. `NeuralCoreArtwork.swift` keeps its wrappers and dispatches the three layers.

## Preserved behaviour

- Widget kinds, families, disabled margins, the phone's near-black and the Watch's clear background, and both tap destinations.
- The timer-mask selector stack: 48 scenes on iPhone and 40 on Watch over the same two-second loop, one hoisted background, one hoisted foreground and one wordmark.
- Reduce Motion, reduced-luminance and unavailable-font policy, the static fallback phase, and selector identity.
- The wordmark's position, size and weight. It takes the palette's brightest tone.
- The state provider, timeline cadence and reload policy. Nothing new polls, schedules or calls a service.
Neither `JARVISNeuralCoreArtwork` nor `JARVISNeuralCoreFrameArtwork` takes telemetry any more. The widget entries still carry it, solely for the existing render-diagnostic log line. The two widget gallery descriptions no longer call the artwork state-driven.

## Verification

- **Full verifier:** `bash scripts/verify-jarvis-app.sh` exited 0. That covers XcodeGen, the Node and Python suites, source contracts, JARVISKit (391 tests, 3 expected live-test skips), the render checks, and the iOS and watchOS simulator builds.
- **Render checks:** `bash scripts/verify-neural-core-artwork.sh` passes 196 assertions at four surface sizes. They cover split-versus-complete layers, the frozen fallback, hoisted-layer invariance, motion on both sides, loop closure, level brightness, transparent corners, monochrome silver-white in full colour and accented rendering (RGB spread ≤ 4, as the C2 checks required), and centre dominance. Status independence is now structural: the verifier rejects any mention of telemetry in the artwork sources.
- **The checks can fail:** nine deliberate breakages were each caught, including a non-symmetry rotation step, impulses that do not close the loop, an opaque fill, a missing layer and a tinted palette.
- **iOS unit tests:** run separately on a temporary iPhone 11 / iOS 26.5 simulator, since the verifier only runs them on request. 220 of 221 pass, including all 11 `ReactorTitleTests`. The one failure, `PiTerminalClipboardTests.testPlainPasteButtonRendersWithoutBlackPlatter`, fails the same way on unmodified main `8b78696` on an identical fresh simulator. It is a terminal paste-button pixel test and is not addressed here.
- **Watch hardware architectures:** the Watch widget extension builds in Release for `generic/platform=watchOS`, compiling the new sources for both arm64 and arm64_32. The simulator build alone would not catch 32-bit `Int` or `CGFloat` mistakes.

Two changes to the checks themselves:

- **Tolerance instead of byte equality.** Repeated host renders of one unchanged view occasionally differ by a single level in a few hundred bytes, in the previous artwork as well as this one. Equality checks therefore compare a mean difference against 0.02; a real dependence moves it by two orders of magnitude more.
- **A tighter layer-composition threshold.** The previous 1.5 did not notice the whole foreground layer missing. Measured values are 0 when correct and at least 0.37 with the faintest layer absent, so the threshold is now 0.1.

## Weight comparison

The Watch extension has little memory headroom: earlier records show it killed at 20 MiB when the beam pulses were added. The per-scene layer therefore never blurs, batches same-styled marks into banded paths, and places shared unit ramps by transform.

Host figures, measured the way earlier records describe (the whole selector stack rendered through `ImageRenderer`, without the timer masks):

| Artwork | Added footprint, Watch size, 40 scenes | Per-scene drawing instructions |
|---|---|---|
| Cathedral C2 without beam pulses (Build 165 equivalent) | 15.4–15.5 MiB | 110 KB |
| Cathedral C2 as on main | 16.1–16.2 MiB | 128 KB |
| Connectome | 10.2–10.3 MiB | 115 KB |

The main-branch figure agrees with the 17,236,136 bytes (16.4 MiB) recorded for 40 scenes in the Watch reliability plan, so the method matches. **These are comparative host diagnostics, not Watch peak memory, and they do not establish headroom on the device.**

## Not established

- Any behaviour on a physical iPhone or Watch: appearance, visible animation, memory, energy, accented and vibrant rendering, Always-On, Reduce Motion and VoiceOver.
- Whether the Watch's intermittent animation stalls are affected either way.

Build 272 was installed at the owner's instruction; exact signed 271 is the rollback.
