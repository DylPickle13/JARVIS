import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

import { execScoped, type ScopedExec } from "./lib/exec";

// One REAPER host. The alias must exist in ~/.ssh/config; it is an owner
// setting, not something the model chooses.
const SSH_ALIAS_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;
const REAPER_HOST = (process.env.JARVIS_REAPER_HOST || "mac-mini-16").trim();
const DEFAULT_REMOTE_DIR = process.env.JARVIS_REAPER_BRIDGE_DIR
  || "/Users/dylanrapanan/Library/CloudStorage/GoogleDrive-shredder131517@gmail.com/My Drive/music/reaper/reaper-bridge";
const DEFAULT_TIMEOUT_SECONDS = 10;
const MAX_TIMEOUT_SECONDS = 120;

function clampTimeoutSeconds(value: unknown): number {
  const seconds = typeof value === "number" && Number.isFinite(value) ? value : DEFAULT_TIMEOUT_SECONDS;
  return Math.max(1, Math.min(MAX_TIMEOUT_SECONDS, seconds));
}

function shellQuote(value: string): string {
  return `'${value.replace(/'/g, `'"'"'`)}'`;
}

function truncateForTool(text: string, max = 60_000): string {
  return text.length <= max ? text : `${text.slice(0, max)}\n\n... [truncated ${text.length - max} chars]`;
}

// Earlier schemas exposed `host`. Calls written from older context still pass
// the one valid value; drop it rather than fail them. Any other host is left in
// place so the strict schema rejects it.
export function prepareReaperArguments(raw: unknown): unknown {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return raw;
  const { host, ...rest } = raw as Record<string, unknown>;
  return typeof host === "string" && host.trim() === REAPER_HOST ? rest : raw;
}

async function runBridgeCli(exec: ScopedExec, params: { remoteDir?: string; timeoutSeconds?: number; cliArgs: string[]; stdin?: string; signal?: AbortSignal }) {
  if (!SSH_ALIAS_PATTERN.test(REAPER_HOST)) throw new Error("JARVIS_REAPER_HOST must be a plain ssh alias");
  const remoteDir = params.remoteDir?.trim() || DEFAULT_REMOTE_DIR;
  const timeoutSeconds = clampTimeoutSeconds(params.timeoutSeconds);
  const remoteCommand = [
    `cd ${shellQuote(remoteDir)}`, "&&", "python3 -m reaper_bridge", "--timeout", String(timeoutSeconds),
    ...params.cliArgs.map(shellQuote),
  ].join(" ");

  // BatchMode: a failed key login must error out, never prompt on the terminal.
  const result = await exec("ssh", ["-o", "BatchMode=yes", "--", REAPER_HOST, remoteCommand], {
    stdin: params.stdin ?? "", signal: params.signal, timeout: (timeoutSeconds + 2) * 1000,
  });
  if (params.signal?.aborted) throw new Error("Cancelled");
  if (result.killed) throw new Error(`Timed out after ${timeoutSeconds + 2}s running REAPER bridge command over SSH`);
  if (result.code !== 0) {
    throw new Error([
      `REAPER bridge SSH command failed with code ${result.code}.`,
      result.stderr.trim() ? `stderr:\n${truncateForTool(result.stderr.trim(), 20_000)}` : undefined,
      result.stdout.trim() ? `stdout:\n${truncateForTool(result.stdout.trim(), 20_000)}` : undefined,
    ].filter(Boolean).join("\n\n"));
  }
  return result;
}

function parseJsonMaybe(text: string): unknown | undefined {
  try { return text.trim() ? JSON.parse(text) : undefined; } catch { return undefined; }
}

const shared = {
  timeoutSeconds: Type.Optional(Type.Number({ description: `Seconds; default ${DEFAULT_TIMEOUT_SECONDS}, max ${MAX_TIMEOUT_SECONDS}.` })),
  remoteDir: Type.Optional(Type.String({ description: "Alternate bridge client directory on the REAPER host; default the installed reaper-bridge." })),
};

// The query policy (page sizes, UI-inspection limits, timeout meaning) lives in
// the `reaper` playbook returned by load_tools; see lib/reaper-query-policy.ts.
export function registerReaperBridge(pi: ExtensionAPI, exec: ScopedExec = execScoped) {
  pi.registerTool({
    name: "reaper_ping",
    label: "REAPER Ping",
    description: "Ping the JARVIS REAPER bridge on mac-mini-16 and return the live project status.",
    parameters: Type.Object({ ...shared }, { additionalProperties: false }),
    prepareArguments: prepareReaperArguments,
    async execute(_toolCallId, params, signal) {
      const result = await runBridgeCli(exec, { remoteDir: params.remoteDir, timeoutSeconds: params.timeoutSeconds, cliArgs: ["doctor"], signal });
      return {
        content: [{ type: "text", text: truncateForTool(result.stdout.trim() || "{}") }],
        details: { parsed: parseJsonMaybe(result.stdout), stderr: result.stderr, host: REAPER_HOST },
      };
    },
  });

  pi.registerTool({
    name: "reaper_lua",
    label: "REAPER Lua",
    description: "Run inline Lua inside the live REAPER session on mac-mini-16. The Lua is sent over stdin and is not saved as a script.",
    parameters: Type.Object({
      code: Type.String({ description: "Lua to run inside REAPER; return a JSON-safe table/string/number/boolean/nil. For inspection, select only the needed fields and bound loops at source: normally at most 50 rows and 8 KiB of text, with counts/has_more for further pages." }),
      ...shared,
    }, { additionalProperties: false }),
    prepareArguments: prepareReaperArguments,
    async execute(_toolCallId, params, signal) {
      const result = await runBridgeCli(exec, { remoteDir: params.remoteDir, timeoutSeconds: params.timeoutSeconds, cliArgs: ["run", "-"], stdin: params.code, signal });
      return {
        content: [{ type: "text", text: truncateForTool(result.stdout.trim() || "null") }],
        details: { parsed: parseJsonMaybe(result.stdout), stderr: result.stderr, host: REAPER_HOST },
      };
    },
  });
}

export default function reaperBridge(pi: ExtensionAPI) { registerReaperBridge(pi); }
