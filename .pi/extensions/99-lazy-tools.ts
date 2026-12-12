import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";
import { REAPER_QUERY_GUIDELINES } from "./lib/reaper-query-policy";

export const ALWAYS_ON_TOOLS = [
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

// The single registry of optional groups. Summaries feed the load_tools
// description; playbooks are returned when a group is loaded.
export const TOOL_GROUPS = {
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
    "browser_snapshot",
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
} as const satisfies Record<string, readonly string[]>;

export type ToolGroup = keyof typeof TOOL_GROUPS;

export const GROUP_SUMMARIES: Record<ToolGroup, string> = {
  memory: "durable facts/preferences/workflows; no secrets",
  operation_jarvis: "home lights/plugs, purifier, Cast/Spotify/speech, Tapo security and automations/door protocols",
  github: "GitHub PRs/issues/releases/API through guarded gh; not local git",
  google: "Calendar, Gmail, Drive, Docs, Sheets",
  cron: "private Pi/JARVIS scheduled jobs/results",
  reaper: "live REAPER on mac-mini-16; inline Lua",
  browser: "visible Chrome for rendered/interactive web",
};

export const GROUP_GUIDANCE: Record<ToolGroup, { skill: string; lines: readonly string[] }> = {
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
      "Use `google_workspace` for Calendar, Gmail, Drive, Docs and Sheets; do not guess shell commands like `gdrive`, `gapi`, or `gsutil`.",
      "Actions: `call` with `path` for any Workspace API method, `calendar_events` for Calendar listings, `drive_download_folder` for recursive Drive folders, `help`/`schema` for discovery, and `raw`/`auth` only when needed.",
      "Examples: Calendar `google_workspace({ action: \"calendar_events\", when: \"upcoming\", maxResults: 10, pretty: true })`; Drive list `action:\"call\", path:[\"drive\",\"files\",\"list\"]`; Gmail list `path:[\"gmail\",\"users\",\"messages\",\"list\"], params:{ userId:\"me\", maxResults:10 }`; request bodies go in `body`.",
      "Drive folder download: prefer `folderId` (an exact unique `folderName` also works), keep `destination` under cwd, and use `dryRun: true` to count without writing. `overwrite: true` needs explicit intent: the new copy is downloaded first, the old directory is then moved to the Trash, and version-controlled directories are refused.",
      "Workspace writes/destructive calls require explicit user intent; include IDs, and verify with a read/list call when feasible. Never pass API keys/secrets in params.",
    ],
  },
  operation_jarvis: {
    skill: "Operation JARVIS household control",
    lines: [
      "Prefer `operation_jarvis_*` tools for routine household control. Owner-requested standalone CLI diagnosis/commissioning is allowed with existing confirmation, identity, locking, privacy and unknown-write safeguards intact; the D235 quick-response upload guard is owner-removed, so a new add may proceed after an unknown outcome. Files/shell/SSH/web remain allowed for JARVIS integration diagnosis/maintenance. Plugs control electrical power; media controls playback/speech; security reads devices and controls L930-5 lighting with light-set; automations manages Tapo cloud rules, not Pi cron jobs or Minecraft.",
      "Examples: `operation_jarvis_plugs({action:\"on\",plug:\"lamp\"})`; `operation_jarvis_media({action:\"speak\",text:\"Ready, sir.\"})`; `operation_jarvis_purifier({action:\"set\",setting:\"mode\",value:\"auto\"})`.",
      "Discover unclear selectors with plugs/purifier list, security devices, or automations list. No inferred group writes. Purifier list is discovery; status-all refreshes readings. Wait for writes; retryCooldown is an owner-authorized recovery read only.",
      "For named protocols use automations describe/enable/disable with the exact current name. Enable is not execute. Enabling can cause immediate or later physical actions; disabling does not stop an already sounding alarm. Unknown write outcome means stop, inspect, never replay.",
      "Security is on demand, not monitoring or an assessment that the house is secure. Sensor readings are hub snapshots with unknown radio freshness. Report configuration verification separately from physical acceptance; never expose raw rules, credentials or media.",
    ],
  },
  github: {
    skill: "guarded GitHub CLI",
    lines: [
      "Use `github_cli` for GitHub-hosted objects (PRs, issues, releases, repository settings, API); never run `gh` through `bash`. If the tool is unavailable, report the tool failure.",
      "Pass `args` as CLI tokens after the `gh` binary. Never include GitHub tokens, Authorization headers, or secrets; the tool loads and redacts its configured token.",
      "Use local `bash` for ordinary repository-local `git` status, diff, add, commit, push, log, and branch operations.",
      "Reads and routine writes (create, comment, edit, review) run directly. Destructive or irreversible commands (delete, merge, archive, transfer, cancel, secrets, keys, API writes) are refused unless `allowDangerous: true`; set it only after explicit confirmation. Token-printing and auth commands remain blocked.",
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
      "`reaper_ping` and `reaper_lua` talk to the live REAPER instance on mac-mini-16.",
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
  browser: {
    skill: "visible browser control",
    lines: [
      "`browser` is real visible persistent Chrome: status/open/screenshot/snapshot/click/type/upload/key/scroll/wait/extract/tabs/close.",
      "Load it for open/use/check-site requests and rendered, interactive, logged-in, JavaScript, form, upload/download, screenshot, or web-app work; `web_search`/`fetch_content` remain text-only. Do not ask merely to load the group.",
      "Typical flow: open → screenshot (or snapshot for forms) → act → verify. Check `browser_status` before opening many tabs; use full-page screenshots only when necessary.",
      "Forms: `browser_snapshot` (scope with selector, e.g. form or [role=dialog]) lists fields, current values and [ref=eN]; then click/type/upload by `ref`, or by label / role+name. Refs reset at the next snapshot of that page. Coordinates must come from the latest screenshot; re-screenshot after navigation or scrolling.",
      "Save round trips: add `screenshot:true` to open/click/type/key/scroll/wait instead of a separate screenshot call; batch dependent steps in one assistant message or a codemode script; `browser_key` takes `times`. Prefer waiting for text/selector over fixed ms.",
      "Use `browser_type` with a target and `clear:true` when replacing field contents; it verifies the value (site-reformatted digits and auto-advancing fields pass). `JARVIS_INPUT_UNCERTAIN` means inspect first: screenshot/snapshot/extract still work, then `browser_tabs` switch to the same tab to continue. Use `browser_open` for URL navigation. Do not enter passwords or private data unless explicitly provided for that action.",
      "Upload only explicitly approved local files, prefer `input[type=file]`, and verify attachment with screenshot/snapshot before submitting.",
      "Use `browser_extract` for long page text and links (not typed field values). Close several stale tabs with `browser_tabs({action:\"close\", tabIds:[...]})`. Ask before private/account/purchase/destructive/submit actions and stop for CAPTCHA.",
    ],
  },
};

const GROUP_NAMES = Object.keys(TOOL_GROUPS) as ToolGroup[];
const GROUP_OF_TOOL = new Map<string, ToolGroup>(
  GROUP_NAMES.flatMap((group) => TOOL_GROUPS[group].map((tool) => [tool, group] as [string, ToolGroup])),
);
const LOADABLE_GROUPS_TEXT = `${GROUP_NAMES.map((name) => `${name}=${GROUP_SUMMARIES[name]}`).join("; ")}; all=all loadable groups`;

const loadedGroups = new Set<ToolGroup>();

function unique<T>(values: Iterable<T>): T[] {
  return [...new Set(values)];
}

function isGroupName(value: string): value is ToolGroup {
  return GROUP_NAMES.includes(value as ToolGroup);
}

function parseGroups(values: readonly string[]): { groups: ToolGroup[]; invalid: string[] } {
  const requested = values.map((value) => value.trim().toLowerCase()).filter(Boolean);
  const invalid = requested.filter((value) => value !== "all" && !isGroupName(value));
  const groups = requested.includes("all") ? [...GROUP_NAMES] : unique(requested.filter(isGroupName));
  return { groups, invalid };
}

function selectAvailableTools(pi: ExtensionAPI, names: readonly string[]): string[] {
  const available = new Set(pi.getAllTools().map((tool) => tool.name));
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

function loadedGroupsArray(): ToolGroup[] {
  return GROUP_NAMES.filter((group) => loadedGroups.has(group));
}

function activateToolGroups(pi: ExtensionAPI, groups: readonly ToolGroup[]) {
  for (const group of groups) loadedGroups.add(group);
  const requestedToolNames = unique(groups.flatMap((group) => TOOL_GROUPS[group] as readonly string[]));
  const unlockedToolNames = selectAvailableTools(pi, requestedToolNames);
  const missingToolNames = requestedToolNames.filter((name) => !unlockedToolNames.includes(name));
  const activeBefore = pi.getActiveTools();
  const addedToolNames = unlockedToolNames.filter((name) => !activeBefore.includes(name));
  const activeTools = selectAvailableTools(pi, [...activeBefore, ...addedToolNames]);

  // Keep activation purely additive. Pi records addedToolNames on the load_tools
  // result and uses native deferred definitions on capable providers.
  pi.setActiveTools(activeTools);

  return { allLoadedGroups: loadedGroupsArray(), requestedToolNames, unlockedToolNames, missingToolNames, addedToolNames, activeTools };
}

function summarizeGroups(groups: readonly ToolGroup[]): string {
  if (groups.length === 0) return "baseline";
  return groups.map((group) => `${group} (${TOOL_GROUPS[group].join(", ")})`).join("; ");
}

function buildGuidanceSection(groups: readonly ToolGroup[]): string {
  if (groups.length === 0) return "";
  return [
    "## JARVIS loaded-tool guidance",
    ...groups.map((group) => {
      const guidance = GROUP_GUIDANCE[group];
      return [`### ${group} group — ${guidance.skill} playbook`, ...guidance.lines.map((line) => `- ${line}`)].join("\n");
    }),
  ].join("\n");
}

export default function lazyTools(pi: ExtensionAPI) {
  pi.registerTool({
    name: "load_tools",
    label: "Load Tools",
    description: `Activate optional tools for this session by exact group name: ${LOADABLE_GROUPS_TEXT}.`,
    promptSnippet: "Activate optional tool groups; see its schema for group names.",
    promptGuidelines: [
      "Load a group with load_tools only to call its tools: live REAPER session => `reaper`; GitHub-hosted PRs/issues/releases/repo settings/API => `github` (never bash gh); Google Workspace => `google`; scheduled Pi/JARVIS jobs => `cron` (call `jarvis_cron` before any file search; OS crontab/launchd only when explicitly asked); operating, checking or explaining household devices, security sensors or door protocols => `operation_jarvis`. Commit/push and other local git stay in bash. Debugging or editing JARVIS code and services needs no group.",
      "Load `browser` without asking for open/use/check, rendered/interactive/logged-in/JS/forms/uploads/downloads/screenshots/web-apps; ask before private/account/purchase/destructive/submit.",
      "After load_tools, follow the returned playbook and schemas. Never substitute guessed shell commands or unavailable tools, bypass safety gates or claim actions without tool results.",
      "Codemode: load groups before scripting; use tools.*, return/text(). After one failed correction, use direct tools; check completed actions before retrying.",
    ],
    parameters: Type.Object({
      groups: Type.Array(Type.String(), {
        minItems: 1,
        description: "Group names from the tool description; no aliases.",
      }),
    }),
    executionMode: "sequential",
    async execute(_toolCallId, params) {
      const { groups, invalid } = parseGroups(Array.isArray(params.groups) ? params.groups.map(String) : []);
      if (invalid.length > 0) {
        const validGroups = [...GROUP_NAMES, "all"].join(", ");
        return {
          content: [{ type: "text", text: `Invalid tool group(s): ${invalid.join(", ")}. Valid groups: ${validGroups}. No aliases are supported.` }],
          details: { invalidGroups: invalid, validGroups },
        };
      }
      const activation = activateToolGroups(pi, groups);
      const guidance = buildGuidanceSection(groups);
      const text = [
        `Loaded ${summarizeGroups(groups)}.${activation.addedToolNames.length === 0 ? " These tools were already active." : ""}`,
        activation.missingToolNames.length > 0 ? `Not registered in this session: ${activation.missingToolNames.join(", ")}.` : undefined,
        "Call the tools directly. If a listed tool is not callable, report that instead of substituting shell commands.",
        guidance,
      ].filter(Boolean).join("\n\n");
      return {
        content: [{ type: "text", text }],
        details: {
          groups,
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
    loadedGroups.clear();
    applyBaselineToolSet(pi);
  });

  // Keep search content fetching explicit: never launch later-turn background fetches.
  // A lazy tool recalled from earlier context must be loaded again before use.
  pi.on("tool_call", (event) => {
    if (event.toolName === "web_search") (event.input as { includeContent?: boolean }).includeContent = false;
    const group = GROUP_OF_TOOL.get(event.toolName);
    if (!group || (loadedGroups.has(group) && pi.getActiveTools().includes(event.toolName))) return;
    return {
      block: true,
      reason: `${event.toolName} is not loaded. Call load_tools({ groups: ["${group}"] }) first, then retry.`,
    };
  });

  pi.registerCommand("lazy-tools", {
    description: "Show lazy tool groups, loaded groups, and the active tool set.",
    handler: async (_args, ctx) => {
      ctx.ui.notify(
        `Lazy tool groups: ${LOADABLE_GROUPS_TEXT}\nLoaded groups: ${summarizeGroups(loadedGroupsArray())}\nActive tools: ${pi.getActiveTools().join(", ")}`,
        "info",
      );
    },
  });

  pi.registerCommand("load-tools", {
    description: `Load lazy tool groups for this Pi session: /load-tools ${GROUP_NAMES.join(",")},all`,
    handler: async (args, ctx) => {
      const { groups, invalid } = parseGroups(args.split(/[\s,]+/));
      if (invalid.length > 0 || groups.length === 0) {
        ctx.ui.notify(`Usage: /load-tools <group>[,<group>...]\nGroups: ${LOADABLE_GROUPS_TEXT}.${invalid.length > 0 ? `\nInvalid group(s): ${invalid.join(", ")}. No aliases are supported.` : ""}`, "warning");
        return;
      }
      const activation = activateToolGroups(pi, groups);
      // A slash command has no tool result to carry the playbook; queue it instead.
      pi.sendMessage({
        customType: "jarvis-loaded-tool-guidance",
        content: buildGuidanceSection(groups),
        display: false,
        details: { groups },
      }, { deliverAs: "nextTurn" });
      ctx.ui.notify(
        `Loaded groups: ${summarizeGroups(activation.allLoadedGroups)}\nNewly active tools: ${activation.addedToolNames.join(", ") || "(none)"}\nThe playbook is queued for the next turn. Slash-command loading may refresh the provider cache once.`,
        "info",
      );
    },
  });

  pi.registerCommand("reset-tools", {
    description: "Reset active tools to the JARVIS lazy-tools baseline.",
    handler: async (_args, ctx) => {
      loadedGroups.clear();
      const selected = applyBaselineToolSet(pi);
      ctx.ui.notify(`Reset active tools: ${selected.join(", ")}`, "info");
    },
  });
}
