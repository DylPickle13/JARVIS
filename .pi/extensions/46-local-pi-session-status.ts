import { createHash } from "node:crypto";
import { chmodSync, existsSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";

import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const DEFAULT_JARVIS_ROOT = resolve(process.env.JARVIS_ROOT || process.cwd());
const HEARTBEAT_MS = 2_000;
const PRUNE_INTERVAL_MS = 60_000;
const MAX_STATUS_AGE_MS = 30 * 24 * 60 * 60 * 1000;

// The Pi release this process loaded (not the installed one), so Pi Desk can
// show sessions still awaiting a restart after `pi update`. Optional: a host
// without Pi's module alias (standalone tests) simply reports null.
async function loadedPiVersion(): Promise<string | null> {
  try {
    const module: { VERSION?: unknown } = await import("@earendil-works/pi-coding-agent");
    const value = module?.VERSION;
    return typeof value === "string" && /^[0-9A-Za-z.+-]{1,64}$/.test(value) ? value : null;
  } catch {
    return null;
  }
}

type LocalPiSessionLifecycle = "new" | "idle" | "running" | "compacting" | "unknown";

// Inspect session entries, not visible terminal text or file size. Metadata-only
// sessions are new; restored/forked/compacted conversations are not.
function sessionHasConversation(entries: readonly unknown[]): boolean {
  return entries.some((entry: any) =>
    entry?.type === "compaction" || entry?.type === "branch_summary" ||
    (entry?.type === "message" && ["user", "assistant"].includes(entry.message?.role)),
  );
}

function findProjectRoot(cwd: string): string {
  let current = resolve(cwd || process.cwd());
  while (true) {
    if (existsSync(join(current, ".pi")) && existsSync(join(current, "projects"))) return current;
    const parent = dirname(current);
    if (parent === current) break;
    current = parent;
  }
  return DEFAULT_JARVIS_ROOT;
}

function safeFileName(value: string): string {
  return value.replace(/[^a-zA-Z0-9._-]+/g, "-").slice(0, 180) || "session";
}

function pidIsAlive(value: unknown): boolean {
  const pid = typeof value === "number" ? value : Number(value);
  if (!Number.isInteger(pid) || pid <= 0) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch (error: any) {
    return error?.code === "EPERM";
  }
}

export function registerLocalPiSessionStatus(pi: ExtensionAPI) {
  let root = findProjectRoot(process.cwd());
  let statusDir = join(root, ".pi", "runtime", "local-pi-sessions");
  let statusPath = join(statusDir, `${process.pid}.json`);
  let sessionFile = "";
  let cwd = process.cwd();
  let lifecycle: LocalPiSessionLifecycle = "idle";
  let agentRunning = false;
  let promptActive = false;
  let siriAdmissionPending = false;
  let hasConversation: boolean | undefined;
  let historyProbe: (() => readonly unknown[]) | undefined;
  let compacting = false;
  let idleProbe: (() => boolean) | undefined;
  // Telemetry only. Intentional pushes are sent by the separate notify tool.
  let heartbeat: ReturnType<typeof setInterval> | undefined;
  let lastPruneMs = 0;
  let piVersion: string | null = null;
  const piVersionReady = loadedPiVersion().then((value) => { piVersion = value; });

  function shouldPruneStatusFile(filePath: string, now: number): boolean {
    if (filePath === statusPath) return false;
    let ageMs = 0;
    try {
      ageMs = Math.max(0, now - statSync(filePath).mtimeMs);
    } catch {
      return true;
    }
    if (ageMs > MAX_STATUS_AGE_MS) return true;

    try {
      const payload = JSON.parse(readFileSync(filePath, "utf8"));
      return !pidIsAlive(payload?.pid);
    } catch {
      return false;
    }
  }

  function pruneStatusDir(force = false) {
    const now = Date.now();
    if (!force && now - lastPruneMs < PRUNE_INTERVAL_MS) return;
    lastPruneMs = now;
    try {
      mkdirSync(statusDir, { recursive: true });
      for (const name of readdirSync(statusDir)) {
        if (!name.endsWith(".json")) continue;
        const filePath = join(statusDir, name);
        if (shouldPruneStatusFile(filePath, now)) rmSync(filePath, { force: true });
      }
    } catch {
      // Best-effort local Pi session telemetry cleanup only.
    }
  }

  function resolvedLifecycle(isIdle?: boolean): LocalPiSessionLifecycle {
    if (compacting) return "compacting";
    if (siriAdmissionPending) return "running"; // admission/auth wait or quarantined unknown delivery
    // Removing the Waiting label must not make an open interactive prompt safe
    // for restart-all. It remains busy.
    if (promptActive || agentRunning || isIdle === false) return "running";
    // Positive evidence is monotonic within a session, but resets on a switch.
    // Failed history inspection must never manufacture a New badge.
    if (hasConversation !== true) {
      try {
        const entries = historyProbe?.();
        hasConversation = Array.isArray(entries) ? sessionHasConversation(entries) : undefined;
      } catch { hasConversation = undefined; }
    }
    return hasConversation === true ? "idle" : hasConversation === false ? "new" : "unknown";
  }

  function writeStatus(reason: string) {
    const now = new Date().toISOString();
    pruneStatusDir();
    try {
      mkdirSync(statusDir, { recursive: true });
      const payload = {
        version: 2,
        id: `local:${process.pid}`,
        pid: process.pid,
        lifecycle,
        hasConversation: hasConversation ?? null,
        piVersion,
        source: "pi-extension-local-session-status",
        reason,
        cwd,
        sessionFile,
        updatedAt: now,
      };
      writeFileSync(statusPath, JSON.stringify(payload, null, 2), "utf8");
    } catch {
      // Best-effort local Pi session telemetry only.
    }
  }

  function updateLifecycle(reason: string, isIdle?: boolean) {
    lifecycle = resolvedLifecycle(isIdle);
    writeStatus(reason);
  }

  const unsubscribeSiriAdmission = pi.events?.on("jarvis:siri-admission", (data: any) => {
    siriAdmissionPending = data?.pending === true;
    updateLifecycle("siri-admission", idleProbe?.());
  });

  function removeStatus() {
    try {
      rmSync(statusPath, { force: true });
    } catch {
      // Best-effort local Pi session telemetry only.
    }
  }

  function ensureHeartbeat() {
    if (heartbeat) return;
    heartbeat = setInterval(() => {
      // A compaction callback can run before Pi clears its internal busy flag.
      // Reconcile from the current documented isIdle() contract rather than
      // refreshing a latched Running state indefinitely. Queued continuation
      // and automatic retries keep isIdle() false, so no false idle is emitted.
      if (!compacting && idleProbe) {
        agentRunning = !idleProbe();
        lifecycle = resolvedLifecycle(!agentRunning);
      }
      writeStatus(`heartbeat-${lifecycle}`);
    }, HEARTBEAT_MS);
    heartbeat.unref?.();
  }

  pi.on("session_start", async (_event, ctx) => {
    cwd = ctx.cwd || process.cwd();
    root = findProjectRoot(cwd);
    statusDir = join(root, ".pi", "runtime", "local-pi-sessions");
    sessionFile = ctx.sessionManager.getSessionFile() || "";
    const suffix = sessionFile ? safeFileName(sessionFile) : "ephemeral";
    statusPath = join(statusDir, `${process.pid}-${suffix}.json`);
    idleProbe = () => ctx.isIdle();
    agentRunning = !ctx.isIdle();
    hasConversation = undefined;
    promptActive = false;
    historyProbe = () => ctx.sessionManager.getEntries();
    compacting = false;
    lifecycle = resolvedLifecycle(ctx.isIdle());
    pruneStatusDir(true);
    await piVersionReady; // Already settled in practice; never rejects.
    writeStatus("session-start");
    ensureHeartbeat();
  });

  pi.on("message_start", async (event, ctx) => {
    if (event.message.role !== "user" && event.message.role !== "assistant") return;
    hasConversation = true; // Includes cancelled/failed first turns and ephemeral sessions.
    updateLifecycle("conversation-message-start", ctx.isIdle());
  });

  pi.on("agent_start", async (_event, ctx) => {
    cwd = ctx.cwd || cwd;
    sessionFile = ctx.sessionManager.getSessionFile() || sessionFile;
    agentRunning = true;
    updateLifecycle("agent-start", false);
    ensureHeartbeat();
  });

  // agent_end is not idle: Pi may still retry, compact, or continue. Only
  // agent_settled authoritatively marks the end of automatic agent activity.
  pi.on("agent_end", async (_event, ctx) => {
    cwd = ctx.cwd || cwd;
    sessionFile = ctx.sessionManager.getSessionFile() || sessionFile;
    updateLifecycle("agent-end-awaiting-settle", false);
  });

  pi.on("agent_settled", async (_event, ctx) => {
    cwd = ctx.cwd || cwd;
    sessionFile = ctx.sessionManager.getSessionFile() || sessionFile;
    agentRunning = !ctx.isIdle();
    updateLifecycle("agent-settled", ctx.isIdle());
  });

  pi.on("ui_prompt_start", async () => {
    promptActive = true;
    updateLifecycle("ui-prompt-start");
  });

  pi.on("ui_prompt_end", async (_event, ctx) => {
    promptActive = false;
    agentRunning = !ctx.isIdle();
    updateLifecycle("ui-prompt-end", ctx.isIdle());
  });

  pi.on("session_before_compact", async () => {
    compacting = true;
    updateLifecycle("session-before-compact");
  });

  pi.on("session_compact", async (_event, ctx) => {
    compacting = false;
    agentRunning = !ctx.isIdle();
    updateLifecycle("session-compact", ctx.isIdle());
  });

  pi.on("session_compact_failed", async (_event, ctx) => {
    compacting = false;
    agentRunning = !ctx.isIdle();
    updateLifecycle("session-compact-failed", ctx.isIdle());
  });

  pi.on("session_shutdown", async () => {
    unsubscribeSiriAdmission?.();
    if (heartbeat) clearInterval(heartbeat);
    heartbeat = undefined;
    removeStatus();
  });

  process.once("exit", removeStatus);
}

// ---- Watch terminal speech: latest final assistant text for the tmux-bound pane ----

const MAX_SPEECH_TEXT_BYTES = 32 * 1024;
const PUBLISHER_STARTED_AT = Date.now();
const TMUX_PANE_ID = process.env.TMUX_PANE || "";
const TMUX_SERVER_PID = Number((process.env.TMUX || "").split(",")[1] || 0);

type SpeechSelection = {
  responseID: string;
  text: string;
};

type SpeechMarkerStatus = "empty" | "generating" | "ready" | "unavailable";

/**
 * Select only the final assistant text for the latest user turn on the active
 * Pi branch. Thinking, tool calls, tool results, and intermediate tool-use
 * messages are never copied into Watch speech state.
 */
export function selectWatchTerminalSpeech(entries: readonly any[], sessionID: string): SpeechSelection | undefined {
  let latestUserIndex = -1;
  for (let index = entries.length - 1; index >= 0; index -= 1) {
    const entry = entries[index];
    if (entry?.type === "message" && entry?.message?.role === "user") {
      latestUserIndex = index;
      break;
    }
  }
  if (latestUserIndex < 0) return undefined;

  for (let index = entries.length - 1; index > latestUserIndex; index -= 1) {
    const entry = entries[index];
    const message = entry?.type === "message" ? entry.message : undefined;
    if (message?.role !== "assistant") continue;
    if (message.stopReason !== "stop" && message.stopReason !== "length") continue;
    if (!Array.isArray(message.content)) continue;

    const text = message.content
      .filter((part: any) => part?.type === "text" && typeof part.text === "string")
      .map((part: any) => part.text)
      .join("")
      .trim();
    if (!text) return undefined;

    const entryID = typeof entry.id === "string" ? entry.id : "";
    const responseID = createHash("sha256")
      .update(`${sessionID}\0${entryID}\0${message.timestamp ?? ""}`)
      .digest("hex");
    return { responseID, text };
  }
  return undefined;
}

export function registerWatchTerminalSpeech(pi: ExtensionAPI) {
  const speechDirectory = join(homedir(), "Library", "Application Support", "JARVIS", "terminald", "speech");
  const markerPath = join(speechDirectory, `${process.pid}.json`);

  function publish(status: SpeechMarkerStatus, selection?: SpeechSelection) {
    try {
      mkdirSync(speechDirectory, { recursive: true, mode: 0o700 });
      chmodSync(speechDirectory, 0o700);
      const textBytes = selection ? Buffer.byteLength(selection.text, "utf8") : 0;
      const safeSelection = selection && textBytes <= MAX_SPEECH_TEXT_BYTES ? selection : undefined;
      const effectiveStatus: SpeechMarkerStatus = selection && !safeSelection ? "unavailable" : status;
      const payload = {
        version: 1,
        pid: process.pid,
        paneID: TMUX_PANE_ID,
        tmuxServerPID: Number.isInteger(TMUX_SERVER_PID) ? TMUX_SERVER_PID : 0,
        publisherStartedAt: PUBLISHER_STARTED_AT,
        updatedAt: Date.now(),
        status: effectiveStatus,
        responseID: safeSelection?.responseID ?? "",
        textByteCount: safeSelection ? textBytes : 0,
        text: safeSelection?.text ?? "",
      };
      const temporaryPath = `${markerPath}.${process.pid}.${Date.now()}.tmp`;
      writeFileSync(temporaryPath, `${JSON.stringify(payload)}\n`, { encoding: "utf8", mode: 0o600 });
      chmodSync(temporaryPath, 0o600);
      renameSync(temporaryPath, markerPath);
    } catch {
      // Speech publication is best effort and must never interfere with Pi.
    }
  }

  function publishCurrentResponse(ctx: any) {
    const sessionID = String(ctx.sessionManager.getSessionId() || "");
    const selection = selectWatchTerminalSpeech(ctx.sessionManager.getBranch(), sessionID);
    publish(selection ? "ready" : "empty", selection);
  }

  function removeMarker() {
    try {
      rmSync(markerPath, { force: true });
    } catch {
      // Best-effort private runtime cleanup only.
    }
  }

  pi.on("session_start", async (_event, ctx) => {
    publishCurrentResponse(ctx);
  });

  pi.on("agent_start", async () => {
    publish("generating");
  });

  pi.on("agent_settled", async (_event, ctx) => {
    publishCurrentResponse(ctx);
  });

  pi.on("session_shutdown", async () => {
    process.off("exit", removeMarker);
    removeMarker();
  });

  process.once("exit", removeMarker);
}

export default function(pi: ExtensionAPI) {
  registerLocalPiSessionStatus(pi);
  registerWatchTerminalSpeech(pi);
}
