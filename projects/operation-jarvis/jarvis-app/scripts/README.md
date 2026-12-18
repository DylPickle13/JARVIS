# App scripts

These scripts build, verify, package, and install the Apple apps and terminal service.
Read the [operations guide](../docs/operations.md) before running installers or
signing helpers. The Personal Team procedures below are retained for reference;
they do not establish the current signing setup or authorize a device installation.

The iPhone SwiftTerm renderer needs Xcode's optional Metal component. Install it
once with `xcodebuild -downloadComponent MetalToolchain` if needed.

## Signing and packaging

- `redeploy-jarvis-app.sh`: builds and installs the free-provisioned iPhone
  app through CoreDevice. This is appropriate for iPhone-only iteration, but
  iOS records a `skip watch app install` flag for this route. Do not use it as
  evidence of companion registration or transfer.
- `redeploy-jarvis-watch.sh`: builds and directly installs the Watch product
  against the paired physical Watch. This is the retained Personal Team
  developer-install route. Register the corrected parent package on the iPhone
  first, then check both installed flags before treating the companion install
  as complete.
- `renew-free-signing.sh`: a retained fixed, argument-free manual recovery
  action. Build 144 removes the obsolete iPhone Developer Signing destination
  after paid-program enrollment. The script reads a private mode-600 allowlist from
  `$HOME/Library/Application Support/JARVIS/signing-renewal/config.env`, asks
  Xcode for four fresh Personal Team profiles, archives clean `main` in an
  isolated worktree, audits team/device/profile/signature/hierarchy rules, and
  installs the exact archived host through Apple's paired CoreDevice tunnel and
  then the exact nested Watch app on only the configured devices. Its fixed
  seven-step progress includes a final installed-build verification/relaunch
  phase and retains only the allowlisted phase that failed. Progress is written
  atomically to `status.json`; a duplicate run is locked out. The
  script never uninstalls, unpairs, reboots, or accepts a client command/path.
- `patch-watch-embedding.sh`: keeps XcodeGen's `Embed Watch Content` phase at
  `JARVIS.app/Watch/` (`dstSubfolderSpec = 16`), the Xcode 26 layout accepted by
  the corrected iPhone/Watch target relationship.
## Terminal scripts

- `jarvis-mobile-terminal.sh`: macOS SSH bootstrap for the phone terminal. It
  supplies Homebrew's PATH and maps only fixed slots `1...9` to `jarvis-ios`
  through `jarvis-ios-9`. It creates the selected session detached
  when absent, tolerates concurrent creation, launches Pi's regular main-screen
  TUI without a display-name override, re-sources the checked-in one-line wheel
  bindings, reasserts tmux's accepted latest-client window-size policy without
  issuing a resize, and then attaches the phone PTY. No arguments retain Slot 1
  compatibility; `--slot 1|2|3|4|5|6 --ensure-only` lets the Watch bridge create a
  fixed session without attaching another client or changing its dimensions.
- `jarvis-mobile-copy-refresh.py`: keeps the ten fixed regular-mode Pi sessions'
  tmux copy views live using tmux 3.7c's `refresh-from-pane`. The profile's
  `after-copy-mode[90]` hook (and profile reload) starts one locked worker per
  server, which exits when no allowlisted copy view remains. It samples at most
  10 Hz, compares the live ANSI grid before cloning history, and refreshes only
  changed panes. Active/present selections and unfinished synchronized-output
  frames are checked both before sampling and inside tmux before execution.
  tmux ends a synchronized frame after about one second, so a slow full Pi
  redraw (scrollback cleared, then replayed) could be cloned half-written and
  strand the view at the oldest line. Live history shorter than the copy view's
  (`copy_position_limit`) now marks a rewrite: refresh waits for the replay, or
  3 seconds of stability for a genuine shrink, and restores the reader's distance
  from the live bottom (rewrite guard expires after 10 seconds).
  Only clients viewing the refreshed session are repainted. Scroll anchors,
  regular Pi layout, one-line wheel bindings, and the Watch's base-pane capture
  are retained; no application keystrokes, resizes, session replacements, or
  app rebuilds are involved. Run `python3 scripts/tests/test-copy-refresh.py`
  from the app directory for the isolated-server regression tests. To disable
  immediately: `tmux -L jarvis-mobile set -g @jarvis-copy-refresh-enabled off`.
  For a persistent rollback, remove the copy-refresh block from
  `config/jarvis-mobile.tmux.conf`, unset `after-copy-mode[90]`, and reload the
  profile. Reattaching otherwise re-enables the checked-in setting.
- `install-jarvis-terminald.sh`: installs and starts the separate authenticated
  HTTPS Watch/Siri terminal bridge on TCP `8792`. Build 39 captures a bounded
  ANSI-styled tmux-history grid for local Crown scrolling; build 40 atomically
  pastes a Siri prompt and its Return in one ordered buffer. Build 54 adds a
  response-ID-matched `/v1/terminal/speech` relay: terminald reads only the
  current PID/tmux-bound extension marker, sends its private final text to the
  loopback room-audio JARVIS-voice endpoint, and returns the WAV without exposing text
  in terminal frames. Its lazy shared frame sampler preserves the 100-millisecond
  cadence while batching metadata and ANSI capture into one read-only tmux
  invocation; concurrent long polls share samples, and confirmed input triggers
  an immediate refresh. It does not infer Pi concepts from ANSI, accept arbitrary
  speech text, control hardware, or route through `jarvisd`.
- `jarvis-terminal-provisioning.sh`: prints the private, certificate-pinned
  setup code that is pasted once into iPhone Settings and transferred to the
  paired Watch through WatchConnectivity. Existing LAN setup codes also derive
  stable MagicDNS and current Tailscale bridge fallbacks in build 34; no secret
  retransmission is required. Never commit or post the code's output.
## Verification

- `python3 scripts/tests/test-network-redirects.py`: isolated real URLSession HTTP/HTTPS tests for redirect refusal, certificate pins, and read-only recovery through approved candidates. Generates temporary certificates and uses synthetic credentials; never contacts the installed backend. Included in `verify-jarvis-app.sh`.

- `verify-jarvis-app.sh`: runs the local daemon and package tests,
  plist/shell checks, opaque icon validation, combined iOS/embedded-Watch
  simulator verification, and the standalone watchOS simulator build. Its Watch
  contracts require the exact ANSI mirror, Crown-only read-only viewport, direct
  native keyboard Input, removed prompt rail, centered/safe-inset header and dock,
  brightened Watch foregrounds, compact equal `/`/DEL/Return-symbol keys,
  spinner-free repeatable Backspace, Always On foreground lifecycle, on-view
  Codex/Claude refresh, separate provider indicators, shared sub-30% critical quota threshold, atomic Siri Return,
  and final-text-only authenticated Watch speech playback.
  It also audits the sole host-only bare “Hey JARVIS” two-turn prompt shortcut,
  iPhone's success-only hidden `OpenIntent` handoff, Watch foreground behavior,
  complete removal of host Siri plug intents and greeting audio, immediate-only
  correlated Watch plug/purifier relay writes, bounded command-envelope age,
  removal of queued WatchConnectivity command delivery and response polling, and
  the exact two-kind non-control widget catalogues with all retired plug/purifier
  widget source, App Intents, and built kinds absent. The iPhone terminal
  contract additionally verifies the restored
  fixed-step Pi viewport: native momentum/bounce is disabled, each threshold
  emits at most one immediate SGR wheel event, and no event is queued, paced,
  retried, replayed, or delivered after mouse mode/disconnection. iOS and live
  integration tests remain opt-in.

## Historical free-provisioning procedure

For reference, initial companion registration under free provisioning used these steps:

1. archive/export a signed debugging IPA with Xcode;
2. install the parent IPA through `ideviceinstaller` so CoreDevice's skip-Watch
   option is not used;
3. do **not** rely on **My Watch → Available Apps → Install**: watchOS rejects
   free-profile apps from that source with `MIInstallerErrorDomain Code=111`;
4. install the exact `JARVIS.app/Watch/JARVISWatch.app` from the same archive
   through Xcode/CoreDevice's Watch developer service;
5. verify both installed flags and then test reachability.

For current build checks, installation approval, and recovery, use the
[operations guide](../docs/operations.md), not this historical procedure alone.
