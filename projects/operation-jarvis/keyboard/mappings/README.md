# Key mappings

Part of the unified [Operation JARVIS keyboard project](../README.md). Mappings live here; the legacy `projects/key-mappings` compatibility symlink has been removed.

Mac-side keyboard and mouse remapping using [Karabiner-Elements](https://karabiner-elements.pqrs.org/).

## Setup status

- Karabiner-Elements 16.3.0 is installed and running.
- Required permissions are granted; the virtual HID driver is activated and enabled.
- Core service recognizes the AK820 and loaded the active profile update.
- Active mapping: AJAZZ AK820 mute media key → Play/Pause, scoped to vendor ID `12815` / product ID `20571`.
- Active mouse mapping: Razer DeathAdder Essential 2021 button 4 → toggle Spotify, button 5 → Right Command (⌘) while held; wheel click → area screenshot to clipboard (⌃⌘⇧4). Button 4 launches or focuses Spotify, or hides it when it is already frontmost.
- Rule passes Karabiner's complex-modification linter. An authorized knob-press inspection confirmed `consumer_key_code: mute`; EventViewer was then closed.
- Initial mapping still muted. Enabled Modify events (`ignore: false`) for the AK820 combined keyboard/pointing interface only; core-service logs confirm both AK820 interfaces are now grabbed. Sir confirmed the knob press now triggers Play/Pause.

To disable the mapping, remove or disable its rule in Karabiner-Elements **Complex Modifications**. [Official installation and permissions guide](https://karabiner-elements.pqrs.org/docs/getting-started/installation/).

## Device mappings

| Device | Input | Action |
| --- | --- | --- |
| AJAZZ AK820 | Knob press (`mute` media key) | Play/Pause (active; user confirmed working) |
| AJAZZ AK820 | Knob rotation | Keep volume control |
| Razer DeathAdder Essential 2021 (`1532:0098`) | Side button `button4` | Toggle Spotify: hide (⌘H) if frontmost, otherwise launch/focus |
| Razer DeathAdder Essential 2021 (`1532:0098`) | Side button `button5` | Right Command (⌘) while held |
| Razer DeathAdder Essential 2021 (`1532:0098`) | Wheel click (`button3`) | Area screenshot to clipboard (⌃⌘⇧4) |

AJAZZ vendor/product identifiers were obtained from Karabiner's connected-device inventory. An authorized knob-press inspection confirmed `mute`. The rule matches only this vendor/product pair. The combined keyboard/pointing interface requires Modify events enabled as well as the keyboard-only interface. Any other mute key emitting the same event on this device would also be remapped.

External mice require **Devices → Modify events** before Karabiner can remap them. This is enabled for the Razer pointing interface. The active portable rule is [`razer-app-launchers.json`](razer-app-launchers.json): button 4 sends Command-H when Spotify is frontmost and otherwise runs `/usr/bin/open -b com.spotify.client`, button 5 holds Right Command, and button 3 sends Control-Command-Shift-4 (macOS area selection copied to the clipboard; Esc cancels). The hide entry must stay before the open entry because Karabiner uses the first match. All match with optional modifiers. Normal left/right clicks, scrolling and movement are unchanged. No firmware/HID write, new service, or lighting change is involved. See [Razer lighting status and limitations](../docs/RAZER.md).

The former [`razer-side-buttons-disabled.json`](razer-side-buttons-disabled.json) is retained as a **mutually exclusive alternative**, not an additional active rule. To restore suppression, replace only the current Razer rule with that file's rule; do not enable both or restore an old full configuration over newer edits.

### Side-button deployment (2026-10-03)

The owner authorized the app shortcuts, then requested the reversed assignment: **button 4 → Spotify and button 5 → Chrome** (since changed; see the table above). The pre-change and interim live configurations were backed up under `keyboard-deploy/` before each edit; those backups no longer exist. Only the existing Razer rule's description and button 4/5 actions changed. The wheel-click action, AK820 mapping, device settings and other configuration were compared with the backup and remain identical.

Karabiner's linter accepted the portable rule and the running service reloaded the live configuration without a restart. Both exact launcher commands were tested; `NSWorkspace` confirmed Chrome and Spotify respectively became the foreground app. The owner subsequently confirmed both physical side-button shortcuts work. No input capture or synthetic button presses were performed.

### Wheel-click screenshot (2026-12-10)

The owner chose wheel click → area screenshot to clipboard. Live configuration was backed up before the edit. Only the Razer rule's description and `button3` action changed (`vk_none` → ⌃⌘⇧4); button 4/5, the AK820 rule, device settings and the remaining configuration were compared with the backup and are identical. Karabiner's linter accepted the portable rule and both core service and console user server reloaded the live file without a restart. This relies on the macOS default "Copy picture of selected area to the clipboard" shortcut remaining enabled. No synthetic button presses were performed; the owner confirmed the physical wheel click works.

After confirmation, the 2026-12-10 cleanup removed that backup and the stale `~/.config/karabiner/karabiner.json.before-*` files (2026-09-24/25). No Karabiner config backups remain; this rule file is the reference for rebuilding the Razer rule.

[Mouse-button documentation](https://karabiner-elements.pqrs.org/docs/help/how-to/mouse-button/)

## Configuration policy

- Keep reviewed, portable rule files in this project when mappings are chosen.
- Karabiner's live configuration lives in `~/.config/karabiner/`; do not replace it wholesale or commit device-specific live state.
- Back up existing configuration before applying rules.
- Mapping rules do not perform firmware changes or vendor HID writes. The separately reviewed AK820 lighting bridge is deployed; its implementation is tracked in [the bridge plan](../docs/KARABINER-BRIDGE.md). The Razer owned-handle extension is also installed; lighting acknowledgements and setting readbacks are verified. The owner confirmed breathing lights and normal clicking/scrolling; lifecycle acceptance remains pending. See [Razer status](../docs/RAZER.md).
- Remapping is Mac-side and requires Karabiner to be running with approved permissions.
- Disable a rule or disable **Modify events** for the device to stop remapping it.
