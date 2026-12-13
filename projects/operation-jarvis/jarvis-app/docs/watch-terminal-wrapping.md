# Watch terminal wide-pane wrapping

## Status

Owner-approved build **249** was installed once on both allowlisted devices and
independently version/launch/process verified on **2026-10-04 at 16:39 EDT**.
Both devices authoritatively reported build 248 before installation; that exact
sealed signed archive remains the immediate rollback. All 18 protected service
records and existing Pi session identities were preserved. No service or Pi
restart, credential change, uninstall, unpairing or installation retry occurred.
The owner confirmed Session 10 wrapping works after installation. Broader
oldest-history, long-editor and VoiceOver acceptance remains unconfirmed.

## Diagnosis

A read-only tmux capture of Session 10 showed a **172 × 43** pane and the complete
answer after the reported last visible word, “Ontario”. The Watch's FIT font is
clamped to a 5.5-point minimum, but its wrap width was still the authoritative
pane's full column count. Desktop-width lines consequently extended past the
Watch's clipped output surface rather than wrapping at its actual capacity.

## Source change

- `WatchTerminalLayout.mirrorDisplayColumns` calculates the cell capacity from
  the available Watch width and the existing FIT font, bounded by the pane width.
- Output uses that capacity for local ANSI-preserving wrapping. Already-fitting
  panes keep the same columns and typography; there is no new mode or larger font.
- The pinned editor uses the same capacity for its unwrapped cursor-following
  viewport. No horizontal gesture or duplicate prompt rail is added.
- When wrapping is required, the Crown's source-row clamp permits scrolling to
  the first source row. The former full-source-page clamp could permanently hide
  leading wrapped lines at the oldest history edge.
- Crown scrolling remains source-row-based and read-only. The bounded history
  endpoint, cache limits, terminal input, polling and speech behavior are unchanged.

The authoritative PTY is never resized. No Pi input, reset or restart is required.

## Verification

An isolated source copy passed:

- **33 WatchTerminal tests**, including the Session 10 sentence through “tip.”,
  preserved ANSI styles, cell capacity at 140–190-point widths with 48–200-column
  panes, and Crown coverage of wrapped history through its oldest row.
- **304 shared tests**, with 3 expected live-integration skips and no failures.
- The unsigned **watchOS simulator build**; only existing deprecation warnings.
- Shell syntax and `git diff --check`.

The frozen build-249 release subsequently passed **173 iPhone tests, 304 shared
tests (3 expected skips), 37 terminal tests and both simulator builds**, plus the
signed archive build. The pre-existing plain-Paste pixel assertion remains the
only native test exclusion. All four candidate and exact rollback-248 bundles
passed signature, byte-identical profile, unchanged-entitlement and payload-seal
audits; existing signing authority and dependency locks were reused without
portal/provisioning changes. No rebuild occurred between audit and installation.

The verification script's source contract now requires Watch-capacity wrapping
instead of full-pane-width overflow. The entire repository verifier and the
remaining physical acceptance checks were not run. Frozen source, logs, result bundle, exact signed
archive, audit and one-shot installation evidence are retained privately in
`20261004T202531Z-build249-watch-wrapping`.

After owner acceptance and the fix's commit/push, authorized cleanup removed
superseded build-244/245/247 binaries and deduplicated the initial verification
checkout, reclaiming **340.43 MiB net allocated space**. Signed builds **249 and
248** remain, with seals/signatures/frozen inputs reverified; every historical
source, audit, deployment log and test result is retained. No service or Pi
identity changed. See [current recovery retention](operations.md#current-recovery-retention-and-cleanup).

## Padded Pi box rows — build 271

**Symptom.** Tool-call and compaction boxes on the Watch rendered as a striped
“comb”: full-width background bars alternating with dark rows that kept only a
few background cells at the left edge.

**Diagnosis.** `tmux capture-pane -e -N` shows Pi padding every box row to the full
PTY width with background-coloured spaces (e.g. `48;2;58;48;85` for compaction).
`WatchTerminalANSIParser.wrapped` only trimmed or broke at default-background
whitespace, so that padding was treated as content. When the pane was a few
columns wider than the Watch's cell capacity, every box row wrapped into a full
bar plus a short stub (for example 61 → 58 + 3). This was reproduced exactly in
the watchOS simulator with the captured compaction box.

**Fix** (`JARVISKit/Sources/JARVISKit/WatchTerminal.swift`). When a row exceeds the
Watch's capacity, its trailing whitespace run of one style is removed as padding
and each visual row is refilled to the Watch width in that style. Whitespace with
the padding's background becomes a valid word break, so long text inside boxes
word-wraps instead of hard-breaking mid-word. Default-background wrapping, the
divider truncation, the editor viewport and the PTY are unchanged.

**Verification.** New tests `testPaddedPiBoxRowsDoNotWrapIntoStripedStubs`
(61- and 172-column panes: one solid 58-cell row per box row) and
`testLongTextInsidePaddedBoxWordWrapsAndKeepsBackgroundFilled`; all
WatchTerminal tests pass, and a watchOS simulator render now shows one solid block.
Build 271 was installed on both devices; see
[operations](operations.md#watch-terminal-box-rendering--build-271-installed-on-both-devices).

## Readable fixed font — build 273

**Symptom.** Watch terminal text was too small to read comfortably.

**Diagnosis.** `WatchTerminalLayout.mirrorFontSize` fitted the PTY width into the
Watch and clamped to 5.5–8 pt. On a Series 11 46 mm (~182 pt of text width) even
the narrowest live pane (60 columns) needed 4.97 pt, so every session rendered at
the 5.5 pt floor; 8 pt was reachable only for panes of ≤37 columns.

**Change.**

- `WatchTerminalLayout.mirrorFontSize` is a fixed **9 pt** for output and the live Pi
  editor; wide panes reflow locally (~33 cells) through the existing wrapper. The PTY
  is never resized.
- `WatchTerminalFrame.liveEditorFooterRange` exposes Pi's status rows beneath the
  editor's lower divider; they render at `mirrorFooterFontSize` (**5.5 pt**) to
  preserve output rows.
- Non-bold spans use **medium** weight for OLED legibility; bold stays bold.
- Span backgrounds now fill the full row height and row heights are pixel-aligned.
  At 9 pt the glyph box (~10.8 pt) no longer covered the 11.16 pt row, so stacked box
  rows showed irregular 1 px seams.
- Header, status overlay, input dock, key palette and the waiting message are unchanged.

**Verification.** Layout tests were updated for the fixed font (wide panes reflow,
fitting panes keep exact columns, footer range for both editor fixtures). A Series 11
46 mm simulator, read-only against live terminald, rendered sessions 1, 4 and 10 with
seam-free boxes. Build 273 was installed on both devices; see
[operations](operations.md#larger-watch-terminal-font--build-273-installed-on-both-devices).

## Immersive terminal and 7.5 pt text — build 274

Owner feedback on 273: 9 pt was larger than needed, and the header and dock took
~40% of the display. Build 274 makes the terminal immersive.

- **Font:** `WatchTerminalLayout.mirrorFontSize` is **7.5 pt** (≈39 cells on a
  Series 11 46 mm; 9.5 pt pixel-aligned rows). Footer status rows stay 5.5 pt.
- **Hidden by default:** terminal text uses the full terminal height (6 pt top /
  3 pt bottom insets clear the hint strip and rounded display corners). That is
  ~19 output rows instead of ~9 with 273's always-visible header and dock.
- **Tap toggles** the header and dock; they auto-hide after 4 s idle. Every dock,
  key-palette and speaker action resets the timer; **Enter** hides after 1.5 s so the
  response is readable. Swipes still need 24 pt of travel, so taps never page.
- **Header** slides in over the oldest rows on a near-opaque fade (no text reflow).
  The **dock** pushes the bottom-aligned output up, so the live editor stays visible
  while typing. The dock is hidden, never removed, so a keyboard presented by its
  Input field survives auto-hide.
- **Pinned:** the dock stays while the key palette is open, Ctrl is latched, or
  input/backspace is in flight. The header stays while speech plays or the terminal
  is not live. VoiceOver always shows both; Always-On always hides both.
- **Reveals:** opening the terminal (including notification taps) shows both for 3 s;
  switching sessions shows the header for 1.5 s.
- **Hints while hidden:** the 2 pt session strip, a status dot only when not live,
  and the Crown `↑N` history offset. They are non-interactive.
- Reduce Motion uses fades only. The rules live in the pure, unit-tested
  `WatchTerminalChromeState`/`WatchTerminalChromeTiming` (`WatchTerminalChrome.swift`).

The Watch double-tap shortcut was considered and deliberately not used. Wrist flick is
not offered to third-party apps.

**Physical acceptance:** tap toggling and auto-hide, typing through Input and Enter,
the key palette, Always-On, and whether the first/last rows clear the rounded
corners. Simulator screenshots do not apply the display's corner mask.

## Physical acceptance (installed build 249)

1. Open Session 10 with its existing wide pane. Confirm the complete final answer
   is visible, including words after “Ontario”, without horizontal panning.
2. Use the Crown through wrapped output and the oldest available history.
3. Check a normally fitting narrow pane for unchanged typography and layout.
4. With explicit permission for a test input, check that a long editor line still
   follows the cursor and that normal terminal input is unchanged.
