import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";
import { REAPER_QUERY_GUIDELINES } from "./lib/reaper-query-policy";

type CanonicalToolGroup =
  | "memory"
  | "operation_jarvis"
  | "github"
  | "google"
  | "cron"
  | "browser"
  | "reaper"
  | "apple_notes"
  | "maps";
type ToolGroup = CanonicalToolGroup | "all";
type ConcreteToolGroup = CanonicalToolGroup;
type GuidanceGroup = ConcreteToolGroup;

const ALWAYS_ON_TOOLS = [
  "read",
  "bash",
  "edit",
  "write",
  "grep",
  "ssh",
  "web_search",
  "fetch_content",
  "get_search_content",
  "notify",
  "load_tools",
] as const;

const TOOL_GROUPS: Record<ConcreteToolGroup, readonly string[]> = {
  memory: ["memory"],
  operation_jarvis: ["operation_jarvis_presence", "operation_jarvis_plugs", "operation_jarvis_purifier", "operation_jarvis_media", "operation_jarvis_security", "operation_jarvis_automations"],
  github: ["github_cli"],
  google: ["google_workspace"],
  cron: ["jarvis_cron"],
  reaper: ["reaper_ping", "reaper_lua"],
  browser: [
    "browser_status",
    "browser_open",
    "browser_screenshot",
    "browser_click",
    "browser_type",
    "browser_upload",
    "browser_key",
    "browser_scroll",
    "browser_wait",
    "browser_extract",
    "browser_tabs",
    "browser_close",
  ],
  apple_notes: [
    "apple_notes_search",
    "apple_notes_read",
    "apple_notes_write",
    "apple_notes_update",
    "apple_notes_delete",
  ],
  maps: ["maps"],
};

const GROUP_SUMMARIES: Record<ConcreteToolGroup, string> = {
  memory: "durable facts/preferences/workflows; no secrets",
  operation_jarvis: "home lights/plugs, purifier, Cast/Spotify/speech, Tapo security and automations/door protocols",
  github: "guarded GitHub CLI",
  google: "Calendar, Gmail, Drive, Docs, Sheets",
  cron: "private Pi/JARVIS scheduled jobs/results",
  reaper: "live REAPER on mac-mini-16; inline Lua",
  browser: "visible Chrome for rendered/interactive web",
  apple_notes: "Apple Notes read/write; iCloud default",
  maps: "Google Maps places/addresses/directions/travel time",
};

const GROUP_NAMES = Object.keys(TOOL_GROUPS) as ConcreteToolGroup[];
const LOADABLE_GROUPS_TEXT = `${GROUP_NAMES.map((name) => `${name}=${GROUP_SUMMARIES[name]}`).join("; ")}; all=all loadable groups`;
const BASELINE_TOOLS_TEXT = "coding, ssh, web_search/fetch_content/get_search_content, notify";
const LOAD_TOOLS_DESCRIPTION = `Activate optional tools for this session by exact group name: ${LOADABLE_GROUPS_TEXT}.`;
const LOAD_TOOLS_PROMPT_SNIPPET = "Activate optional tool groups; see its schema for group names.";

const GROUP_GUIDANCE: Record<GuidanceGroup, { skill: string; lines: readonly string[] }> = {
  memory: {
    skill: "durable memory",
    lines: [
      "Use `memory` only for stable durable facts, preferences, lessons, project notes, or workflows that should survive future sessions. Memory is explicit-only; there is no automatic prompt-time recall.",
      "Never store secrets, credentials, tokens, private personal data, or transient one-off details.",
      "Search before writing. Prefer concise current knowledge with documentation links, not per-turn build/deployment logs. Use project/topic keys and tags to find/update the existing topic entry.",
      "For a materially changed fact, remember its replacement with supersedes:[old IDs]; old entries remain historical and are excluded unless include_superseded:true. Never infer supersession without evidence. verified_at is an actual evidence date (YYYY-MM-DD), not creation time; source should identify the evidence.",
      "Recall is historical context, not live state or permission to act. Verify mutable state and follow current instructions. forget permanently purges the memory and its event history; do not bulk-forget history as cleanup.",
    ],
  },
  google: {
    skill: "google-access",
    lines: [
      "Use `google_workspace` for Workspace intents: Calendar/events/schedule, Gmail/email/mail, Drive/files/folders, Docs, and Sheets; do not guess shell commands like `gdrive`, `gapi`, or `gsutil`.",
      "Actions: `calendar_events` for Calendar, `drive_download_folder` for recursive Drive folders, generic `call` with `path` for Workspace APIs, `status`/`services`/`help`/`schema` for discovery, and `auth`/`raw` only when needed.",
      "Examples: Calendar `google_workspace({ action: \"calendar_events\", calendarId: \"primary\", when: \"upcoming\", maxResults: 10, pretty: true })`; Drive list `path:[\"drive\",\"files\",\"list\"]`; Gmail list `path:[\"gmail\",\"users\",\"messages\",\"list\"], params:{ userId:\"me\", maxResults:10 }`; Docs/Sheets use `call` plus `help`/`schema`.",
      "Drive folder download: use `action: \"drive_download_folder\"`, prefer `folderId` (exact unique `folderName` also works), keep `destination` under cwd, use `dryRun: true` to count without writes, and only use `overwrite: true` with explicit intent. Supports subfolders, Google editor exports, JSON media, and manifests.",
      "Workspace writes/destructive calls require explicit user intent; include IDs, request body under `json`/`body`, and verify with a read/list call when feasible. Never pass API keys/secrets in params.",
    ],
  },
  operation_jarvis: {
    skill: "Operation JARVIS household control",
    lines: [
      "Prefer `operation_jarvis_*` tools for routine household control. Owner-requested standalone CLI diagnosis/commissioning is allowed with existing confirmation, identity, locking, privacy and unknown-write safeguards intact; the D235 quick-response upload guard is owner-removed, so a new add may proceed after an unknown outcome. Plugs control electrical power; media controls playback/speech; security reads devices and controls L930-5 lighting with light-set; automations manages Tapo cloud rules, not Pi cron jobs or Minecraft.",
      "Examples: `operation_jarvis_plugs({action:\"on\",plug:\"lamp\"})`; `operation_jarvis_media({action:\"speak\",text:\"Ready, sir.\"})`; `operation_jarvis_purifier({action:\"set\",setting:\"mode\",value:\"auto\"})`.",
      "Discover unclear selectors with plugs/purifier list, security devices, or automations list. No inferred group writes. Purifier list is discovery; status-all refreshes readings. Wait for writes; retryCooldown is an owner-authorized recovery read only.",
      "For named protocols use automations describe/enable/disable with the exact current name. Enable is not execute. Enabling can cause immediate or later physical actions; disabling does not stop an already sounding alarm. Unknown write outcome means stop, inspect, never replay.",
      "Security is on demand, not monitoring or an assessment that the house is secure. Sensor readings are hub snapshots with unknown radio freshness. Report configuration verification separately from physical acceptance; never expose raw rules, credentials or media.",
    ],
  },
  github: {
    skill: "guarded GitHub CLI",
    lines: [
      "For GitHub or `gh` work, load the `github` group and use `github_cli`; never run `gh` through `bash`. If the unlocked tool is unavailable, report the tool failure.",
      "Pass `args` as CLI tokens after the `gh` binary. Never include GitHub tokens, Authorization headers, or secrets; the tool loads and redacts its configured token.",
      "Use local `bash` for ordinary repository-local `git` status, diff, add, commit, log, and branch operations.",
      "Set `allowDangerous: true` only after explicit confirmation for dangerous GitHub mutations; token-printing and unsafe auth commands remain blocked.",
    ],
  },
  cron: {
    skill: "private scheduled jobs",
    lines: [
      "Use `jarvis_cron` for Pi/JARVIS scheduled jobs, including questions like 'what cron jobs are running?', 'what scheduled jobs exist?', or 'is there a briefing job?'.",
      "For existence checks by job name, call `jarvis_cron({ action: \"list\" })` and filter the returned jobs; do not grep the repository or inspect OS crontab unless the user explicitly asks for OS cron/launchd.",
      "The scheduler commits sanitized output-producing successes and every failure to bounded owner-only local history; silent successful checks remain silent.",
      "Common actions: `status`, `list`, `add`, `set_category`, `remove`, `enable`, `disable`, `run`, `runs`, `output`, `install`, and `uninstall`.",
      "Categories organize jobs only: use `category` on add, `list` with `category` to filter, or `set_category` with `jobId` and `category` to move a job. Empty/Uncategorized clears the assignment; schedules and execution are unchanged.",
      "Adding a job requires `schedule` and `prompt`; schedules can be relative (`+5m`), intervals (`5m`), cron, or ISO depending on the runner.",
      "`run` starts one detached manual run; inspect retained history with `runs` and a specific result with `output`.",
      "Treat set_category/remove/disable/install/uninstall changes as mutating operations: require clear user intent and summarize what changed.",
    ],
  },
  reaper: {
    skill: "live REAPER inline Lua bridge",
    lines: [
      "Use `reaper_ping` and `reaper_lua` (load `reaper` to discover their schemas if needed); these tools talk to the live REAPER instance on mac-mini-16.",
      "Use `reaper_lua` for live-session inspection or edits by sending inline Lua only. Do not save temporary task scripts for REAPER work.",
      "For edits, write any desired `reaper.Undo_BeginBlock()` / `reaper.Undo_EndBlock()` directly in the Lua snippet; the bridge intentionally has no hardcoded action wrappers.",
      "Return JSON-safe Lua tables from `reaper_lua` so results are easy to inspect.",
      ...REAPER_QUERY_GUIDELINES,
      "Do not guess REAPER/ReaScript API signatures. Before using any unfamiliar REAPER API call, inspect official docs, local bridge examples, or known project examples.",
      "If a REAPER API call returns an unexpected value/type, stop immediately and look up the API before retrying. Do not make a second guessed attempt.",
      "Capture all return values for REAPER API functions unless the signature has been verified; many return multiple values. Use `reaper.APIExists(\"FunctionName\")` for common availability checks.",
      "Official ReaScript API reference: https://www.reaper.fm/sdk/reascript/reascripthelp.html",
    ],
  },
  apple_notes: {
    skill: "Apple Notes",
    lines: [
      "For Apple Notes requests, use the exact `apple_notes_*` tool; discover unfamiliar schemas with `load_tools({ groups: [\"apple_notes\"] })`; do not use SQLite, Shortcuts, JXA, shell scripts, or guessed Notes commands.",
      "The tools use macOS Notes automation with iCloud → Notes as the write default. Search/read may omit `folder` to scan non-deleted iCloud folders.",
      "Only claim an operation succeeded when the tool returns status:succeeded (and a note id for mutations). FAILED, isError, empty output, or 'no result' NEVER mean success. A permission/readiness failure needs the user's approval on the Mac desktop; do not keep retrying or claim completion. An unconfirmed mutation may have happened: read/search to verify before attempting it again.",
      "Use `apple_notes_read` before updating or deleting when the note id is unknown. Prefer stable note ids over title fallbacks; ambiguous titles fail safely.",
      "`apple_notes_update` requires an explicit `mode`: `replace` preserves the title and replaces the body; `append` adds plaintext after the current note.",
      "`apple_notes_delete` moves the note to Recently Deleted. It requires confirmation, and UI-capable sessions show an additional confirmation dialog.",
    ],
  },
  maps: {
    skill: "Google Maps",
    lines: [
      "Use `maps` for Google Maps/location questions. It has exactly one parameter: query.",
      "Pass the natural-language request unchanged when possible; the tool chooses place search, geocoding, or Routes API.",
      "Ambiguous local searches (e.g. 'coffee near me') use configured context; default Pickering, Ontario, Canada.",
      "Do not pass API keys or hidden location details in query. If configuration is missing, tell sir to set GOOGLE_MAPS_API_KEY in .env.",
    ],
  },
  browser: {
    skill: "visible browser control",
    lines: [
      "`browser` is real visible persistent Chrome: status/open/screenshot/click/type/upload/key/scroll/wait/extract/tabs/close.",
      "Load it for open/use/check-site requests and rendered, interactive, logged-in, JavaScript, form, upload/download, screenshot, or web-app work; `web_search`/`fetch_content` remain text-only. Do not ask merely to load the group.",
      "Typical flow: open → viewport screenshot → act → screenshot or extract to verify. Check `browser_status` before opening many tabs; use full-page screenshots only when necessary.",
      "Prefer selectors or visible text when unambiguous. Coordinate clicks must use the latest viewport screenshot; re-screenshot after navigation or significant changes because coordinates can go stale.",
      "Use `browser_type` with a selector and `clear:true` when replacing field contents; use `browser_open` for URL navigation. Do not enter passwords or private data unless explicitly provided for that action.",
      "Upload only explicitly approved local files, prefer `input[type=file]`, and verify attachment with screenshot/extract before submitting.",
      "Use `browser_extract` for long DOM text, links, and forms. Ask before private/account/purchase/destructive/submit actions and stop for CAPTCHA.",
    ],
  },
};

const GroupName = Type.String();

let loadedGroups = new Set<ConcreteToolGroup>();

function unique(names: Iterable<string>): string[] {
  return [...new Set(names)];
}

function canonicalGroup(group: ToolGroup): ConcreteToolGroup | undefined {
  if (group === "all") return undefined;
  return GROUP_NAMES.includes(group as ConcreteToolGroup) ? (group as ConcreteToolGroup) : undefined;
}

function isToolGroupName(value: string): value is ToolGroup {
  return value === "all" || GROUP_NAMES.includes(value as ConcreteToolGroup);
}

function expandGroups(groups: readonly ToolGroup[]): ConcreteToolGroup[] {
  if (groups.includes("all")) return [...GROUP_NAMES];
  return unique(groups.map(canonicalGroup).filter((group): group is ConcreteToolGroup => Boolean(group))) as ConcreteToolGroup[];
}

function desiredToolsFor(groups: readonly ConcreteToolGroup[] = []): string[] {
  return unique([
    ...ALWAYS_ON_TOOLS,
    ...groups.flatMap((group) => TOOL_GROUPS[group]),
  ]);
}

function existingToolNames(pi: ExtensionAPI): Set<string> {
  return new Set(pi.getAllTools().map((tool) => tool.name));
}

function selectAvailableTools(pi: ExtensionAPI, names: readonly string[]): string[] {
  const available = existingToolNames(pi);
  return unique(names).filter((name) => available.has(name));
}

function applyBaselineToolSet(pi: ExtensionAPI): string[] {
  // Preserve opt-in orchestration selected by settings/CLI. Do not force it on:
  // project overrides, --exclude-tools and disabled built-in extensions must work.
  const orchestration = pi.getActiveTools().filter((name) => name === "codemode");
  const selected = selectAvailableTools(pi, [...ALWAYS_ON_TOOLS, ...orchestration]);
  pi.setActiveTools(selected);
  return selected;
}

function loadedGroupsArray(): ConcreteToolGroup[] {
  return GROUP_NAMES.filter((group) => loadedGroups.has(group));
}

function mergeLoadedGroups(groups: readonly ConcreteToolGroup[]): ConcreteToolGroup[] {
  for (const group of groups) loadedGroups.add(group);
  return loadedGroupsArray();
}

function resetLoadedGroups(): void {
  loadedGroups.clear();
}

function loadedTools(pi: ExtensionAPI): string[] {
  return selectAvailableTools(pi, unique([
    ...desiredToolsFor(loadedGroupsArray()),
    ...pi.getActiveTools().filter((name) => name === "codemode"),
  ]));
}

function activateToolGroups(pi: ExtensionAPI, groups: readonly ConcreteToolGroup[]) {
  const allLoadedGroups = mergeLoadedGroups(groups);
  const requestedToolNames = unique(groups.flatMap((group) => TOOL_GROUPS[group]));
  const unlockedToolNames = selectAvailableTools(pi, requestedToolNames);
  const missingToolNames = requestedToolNames.filter((name) => !unlockedToolNames.includes(name));
  const activeBefore = pi.getActiveTools();
  const addedToolNames = unlockedToolNames.filter((name) => !activeBefore.includes(name));
  const activeTools = selectAvailableTools(pi, unique([...activeBefore, ...addedToolNames]));

  // Keep activation purely additive. Pi records addedToolNames on the load_tools
  // result and uses native deferred definitions on capable providers.
  pi.setActiveTools(activeTools);

  return {
    allLoadedGroups,
    requestedToolNames,
    unlockedToolNames,
    missingToolNames,
    addedToolNames,
    activeTools,
  };
}

function summarizeGroups(groups: readonly ConcreteToolGroup[]): string {
  if (groups.length === 0) return "baseline";
  return groups.map((group) => `${group} (${TOOL_GROUPS[group].join(", ")})`).join("; ");
}

function isAlwaysOnToolName(toolName: string): boolean {
  return (ALWAYS_ON_TOOLS as readonly string[]).includes(toolName);
}

function groupsForToolName(toolName: string): ConcreteToolGroup[] {
  return GROUP_NAMES.filter((group) => TOOL_GROUPS[group].includes(toolName));
}

function buildGuidanceSection(groups: readonly GuidanceGroup[], heading = "JARVIS unlocked-tool guidance"): string {
  if (groups.length === 0) return "";
  const sections = groups.map((group) => {
    const guidance = GROUP_GUIDANCE[group];
    const label = `${group} group`;
    return [`### ${label} — ${guidance.skill} playbook`, ...guidance.lines.map((line) => `- ${line}`)].join("\n");
  });
  return [
    `## ${heading}`,
    "Use listed tools directly; do not guess external command names.",
    "If an unlocked tool is missing from callable schema, report schema refresh failure.",
    ...sections,
  ].join("\n");
}

export default function lazyTools(pi: ExtensionAPI) {
  // Feature-detect so stock Pi still works with explicit loading. Hidden execution
  // is opt-in, not a fallback for every inactive/disabled registered tool.
  const lazyAPI = pi as ExtensionAPI & { setLazyTools?: (names: string[]) => void };
  const autoLoadEnabled = typeof lazyAPI.setLazyTools === "function" && process.env.JARVIS_PI_LAZY_AUTOCALL !== "0";
  function configureLazyExecution() {
    lazyAPI.setLazyTools?.(autoLoadEnabled
      ? selectAvailableTools(pi, GROUP_NAMES.flatMap((group) => TOOL_GROUPS[group]))
      : []);
  }

  pi.registerTool({
    name: "load_tools",
    label: "Load Tools",
    description: LOAD_TOOLS_DESCRIPTION,
    promptSnippet: LOAD_TOOLS_PROMPT_SNIPPET,
    promptGuidelines: [
      "Load groups before use: REAPER => `reaper`, then `reaper_lua` (inline Lua only); GitHub/gh => `github`, then `github_cli` (never bash gh); Apple Notes => `apple_notes`, then exact `apple_notes_*` tools; Google => `google`; Maps/places/directions => `maps`. Local git => bash. Home controls/security/status/sensors/door protocols, including explanations => immediately load `operation_jarvis`; prefer its tools for routine device operations. Owner-requested standalone CLI diagnosis/commissioning is allowed with existing confirmation, identity, locking, privacy and unknown-write safeguards intact; the D235 quick-response upload guard is owner-removed, so a new add may proceed after an unknown outcome. Files/shell/SSH/web remain allowed for JARVIS integration diagnosis/maintenance. Never bypass safety gates or claim actions without tool results.",
      "Scheduled-job existence/list/check => load `cron`, call `jarvis_cron` first; no file search or OS crontab unless explicitly OS cron/launchd.",
      "Keep pi-web-access descriptions/parameters/defaults stock. Load `browser` without asking for open/use/check, rendered/interactive/logged-in/JS/forms/uploads/downloads/screenshots/web-apps; ask before private/account/purchase/destructive/submit.",
      "Use returned schemas/playbooks, not guessed shell substitutes or unavailable/excluded tools. Auto-loading, when supported, retains safety checks and executes calls once.",
      "Codemode: load groups before scripting; use tools.*, return/text(). After one failed correction, use direct tools; check completed actions before retrying.",
    ],
    parameters: Type.Object({
      groups: Type.Array(GroupName, {
        minItems: 1,
        description: "Group names from the tool description; no aliases.",
      }),
    }),
    executionMode: "sequential",
    async execute(_toolCallId, params) {
      const requestedGroups = Array.isArray(params.groups)
        ? (params.groups as unknown[]).map((group) => String(group).trim().toLowerCase()).filter(Boolean)
        : [];
      const invalidGroups = requestedGroups.filter((group) => !isToolGroupName(group));
      if (invalidGroups.length > 0) {
        const validGroupNames = [...GROUP_NAMES, "all"].join(", ");
        return {
          content: [
            {
              type: "text",
              text: `Invalid tool group(s): ${invalidGroups.join(", ")}. Valid groups: ${validGroupNames}. No aliases are supported.`,
            },
          ],
          details: {
            invalidGroups,
            validGroups: validGroupNames,
          },
        };
      }
      const groups = requestedGroups as ToolGroup[];
      const expandedGroups = expandGroups(groups);
      const activation = activateToolGroups(pi, expandedGroups);
      const guidance = buildGuidanceSection(expandedGroups, "JARVIS loaded-tool guidance");
      return {
        content: [
          {
            type: "text",
            text: [
              `Loaded: ${summarizeGroups(expandedGroups)}.`,
              `Unlocked tools: ${activation.unlockedToolNames.length > 0 ? activation.unlockedToolNames.join(", ") : "(none)"}.`,
              activation.addedToolNames.length > 0 ? `Newly activated schemas: ${activation.addedToolNames.join(", ")}.` : "All available tools in the requested groups were already active.",
              activation.missingToolNames.length > 0 ? `Unavailable requested/context-specific tools: ${activation.missingToolNames.join(", ")}. Use only the unlocked tools above unless a later session registers the missing tool.` : undefined,
              "Use unlocked tools directly on the next step and later turns. Pi anchors newly activated schemas at this tool result on providers with native deferred loading. Optional schemas reset when the Pi session restarts or when /reset-tools is used.",
              guidance || undefined,
            ]
              .filter(Boolean)
              .join("\n\n"),
          },
        ],
        details: {
          groups: expandedGroups,
          loadedGroups: activation.allLoadedGroups,
          requestedToolNames: activation.requestedToolNames,
          unlockedToolNames: activation.unlockedToolNames,
          addedToolNames: activation.addedToolNames,
          activeTools: activation.activeTools,
          missingTools: activation.missingToolNames,
          guidance,
        },
      };
    },
  });

  pi.on("session_start", () => {
    resetLoadedGroups();
    applyBaselineToolSet(pi);
    configureLazyExecution();
  });

  pi.on("tool_call", (event) => {
    const removedMapsToolName = ["google", "maps"].join("_");
    if (event.toolName === removedMapsToolName) {
      return {
        block: true,
        reason: "This removed location-grounding tool is disabled in this JARVIS Pi configuration. Use web_search/fetch_content with official sources, or a browser/manual route link when needed.",
      };
    }

    if (isAlwaysOnToolName(event.toolName)) return;
    const groups = groupsForToolName(event.toolName);
    if (groups.length === 0 || (groups.some((group) => loadedGroups.has(group)) && pi.getActiveTools().includes(event.toolName))) return;
    if (!autoLoadEnabled) {
      return {
        block: true,
        reason: `${event.toolName} is hidden until one of its optional groups is loaded. Call load_tools({ groups: ["${groups[0]}"] }) first, then retry with the exact unlocked tool. Valid group(s): ${groups.map((group) => `"${group}"`).join(", ")}.`,
      };
    }
    if (!existingToolNames(pi).has(event.toolName)) {
      return { block: true, reason: `${event.toolName} is not registered or is excluded in this session.` };
    }
    // Pi resolves the allowlisted wrapped tool and validates arguments before this
    // hook. Activation remains additive; Pi anchors the preflight additions and
    // this guidance on the original call's result, even if a later guard blocks it.
    const group = groups[0];
    const activation = activateToolGroups(pi, [group]);
    return {
      toolResultContent: [{
        type: "text" as const,
        text: [
          `Auto-loaded: ${summarizeGroups([group])}.`,
          `Newly activated schemas: ${activation.addedToolNames.join(", ") || "(none)"}.`,
          buildGuidanceSection([group], "JARVIS auto-loaded-tool guidance"),
        ].join("\n\n"),
      }],
    };
  });

  pi.registerCommand("lazy-tools", {
    description: "Show lazy tool groups, loaded groups, and the active tool set.",
    handler: async (_args, ctx) => {
      const activeTools = pi.getActiveTools();
      ctx.ui.notify(
        `Lazy tool groups: ${LOADABLE_GROUPS_TEXT}\nDirect-call auto-loading: ${autoLoadEnabled ? "enabled" : "unavailable or disabled; use load_tools"}\nLoaded groups: ${summarizeGroups(loadedGroupsArray())}\nLoaded tools: ${loadedTools(pi).join(", ")}\nActive tools: ${activeTools.join(", ")}`,
        "info",
      );
    },
  });

  pi.registerCommand("load-tools", {
    description: `Load lazy tool groups for this Pi session: /load-tools ${GROUP_NAMES.join(",")},all`,
    handler: async (args, ctx) => {
      const requested = args
        .split(/[\s,]+/)
        .map((part) => part.trim().toLowerCase())
        .filter(Boolean);
      const invalid = requested.filter((group) => !isToolGroupName(group));
      const valid = requested.filter(isToolGroupName);
      if (invalid.length > 0 || valid.length === 0) {
        ctx.ui.notify(`Usage: /load-tools <group>[,<group>...]\nCanonical groups: ${LOADABLE_GROUPS_TEXT}.\nAlways-on baseline: ${BASELINE_TOOLS_TEXT}.\n${invalid.length > 0 ? `Invalid group(s): ${invalid.join(", ")}. No aliases are supported.` : ""}`, "warning");
        return;
      }
      const expandedGroups = expandGroups(valid);
      const activation = activateToolGroups(pi, expandedGroups);
      const guidance = buildGuidanceSection(expandedGroups, "JARVIS loaded-tool guidance");
      if (guidance) {
        pi.sendMessage({
          customType: "jarvis-loaded-tool-guidance",
          content: guidance,
          display: false,
          details: { groups: expandedGroups },
        }, { deliverAs: "nextTurn" });
      }
      ctx.ui.notify(
        `Loaded groups for this Pi session: ${summarizeGroups(activation.allLoadedGroups)}\nNewly active tools: ${activation.addedToolNames.join(", ") || "(none)"}\nActive tools: ${activation.activeTools.join(", ")}\nThe group playbook is queued for the next user turn. Note: slash-command activation has no tool-result anchor and may refresh the provider cache once; model-called load_tools uses native deferred loading where supported.`,
        "info",
      );
    },
  });

  pi.registerCommand("reset-tools", {
    description: "Reset active tools to the JARVIS lazy-tools baseline.",
    handler: async (_args, ctx) => {
      resetLoadedGroups();
      const selected = applyBaselineToolSet(pi);
      configureLazyExecution();
      ctx.ui.notify(`Reset active tools: ${selected.join(", ")}`, "info");
    },
  });
}
