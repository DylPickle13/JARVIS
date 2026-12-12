import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { StringEnum } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";
import { findAncestorFile, parseDotEnv } from "./lib/env";
import { truncate } from "./lib/text";
import { alias, projectSecurity, resolveRule, runSecurity, type SecurityRunner } from "./lib/operation-jarvis-security";

// Small model-facing schemas; the existing CLI/backends still own device safety.
export function operationDir(cwd: string): string {
  let current = resolve(cwd);
  while (true) {
    const candidate = join(current, "projects", "operation-jarvis");
    if (existsSync(join(candidate, "jarvis.py"))) return candidate;
    const parent = dirname(current);
    if (parent === current) break;
    current = parent;
  }
  const candidate = join(resolve(process.env.JARVIS_ROOT || process.cwd()), "projects", "operation-jarvis");
  if (!existsSync(join(candidate, "jarvis.py"))) throw new Error("Operation JARVIS installation unavailable");
  return candidate;
}

const credentialKeys = ["SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REFRESH_TOKEN", "SPOTIFY_SP_DC", "SPOTIFY_SP_KEY", "SP_DC", "SP_KEY"];
function secrets(cwd: string, dir: string): string[] {
  const envs = [process.env, parseDotEnv(findAncestorFile(cwd, ".env")), parseDotEnv(join(dir, ".env"))];
  return [...new Set(envs.flatMap(env => credentialKeys.map(key => env[key]?.trim()).filter((v): v is string => !!v && v.length >= 6)))];
}
function redact(value: any, credentials: string[]): any {
  if (typeof value === "string") {
    for (const secret of credentials) value = value.split(secret).join("[REDACTED_CREDENTIAL]");
    return value.replace(/((?:Authorization|Proxy-Authorization)\s*:\s*(?:Bearer|Basic)\s+)\S+/gi, "$1[REDACTED_CREDENTIAL]");
  }
  if (Array.isArray(value)) return value.map(v => redact(v, credentials));
  if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([k, v]) =>
    [k, /authorization|password|secret|token|spotify.*(?:client.?id|sp.?dc|sp.?key)|sp.?dc|sp.?key/i.test(k) ? "[REDACTED_CREDENTIAL]" : redact(v, credentials)]));
  return value;
}
async function run(pi: ExtensionAPI, cwd: string, args: string[], signal: AbortSignal | undefined, timeout: number) {
  const dir = operationDir(cwd);
  const root = resolve(dir, "../..");
  const python = [join(dir, ".venv/bin/python"), join(root, ".venv/bin/python")].find(existsSync) || "python3";
  const credentials = secrets(cwd, dir);
  const result = await pi.exec(python, [join(dir, "jarvis.py"), "--json", ...args], { signal, timeout });
  let payload: any;
  try { payload = redact(JSON.parse(result.stdout), credentials); }
  catch { throw new Error("Operation JARVIS returned invalid output; outcome unverified. Do not replay writes."); }
  if (result.code !== 0 || payload?.ok === false) {
    // Never expose raw stderr/exception text or command lines.
    throw new Error(typeof payload?.error === "string" ? payload.error : "Operation JARVIS failed; outcome unverified. Do not replay writes.");
  }
  return { content: [{ type: "text" as const, text: truncate(String(payload.summary || payload.answer || JSON.stringify(payload))) }], details: payload };
}
const text = (description: string) => Type.Optional(Type.String({ minLength: 1, maxLength: 2048, description }));
const integer = (minimum: number, maximum: number, description: string) => Type.Optional(Type.Integer({ minimum, maximum, description }));
function required(value: unknown, name: string): string {
  if (typeof value !== "string" || !value.trim() || value.trim().startsWith("-") || /[\x00-\x1f]/.test(value)) throw new Error(`${name} is required and must not be an option`);
  return value.trim();
}
function add(args: string[], flag: string, value: unknown) {
  if (value !== undefined) args.push(flag, String(value));
}
function bounds(value: unknown, min: number, max: number, name: string) {
  if (value !== undefined && (typeof value !== "number" || !Number.isInteger(value) || value < min || value > max)) throw new Error(`${name} must be ${min}..${max}`);
}
export function preparePlugArguments(args: unknown): unknown {
  if (!args || typeof args !== "object" || Array.isArray(args)) return args;
  const p = { ...args } as Record<string, any>;
  if (typeof p.plug === "string") p.plug = p.plug.trim().toLowerCase().replace(/[\s_]+/g, "-");
  return p;
}

export default function registerOperationJarvis(pi: ExtensionAPI) {
  pi.registerTool({
    name: "operation_jarvis_presence", label: "Operation JARVIS · Presence",
    description: "Read Dylan's estimated basement (Mac) proximity from the authenticated backend. Only the basement zone is reported; there is no living-room or other room coverage. Unknown/stale is not away; BLE device presence is not proof of human location. No scanning, enrollment or household actions.",
    parameters: Type.Object({}, { additionalProperties: false }),
    async execute(_id, _p, signal, _update, ctx) {
      const dir = operationDir(ctx.cwd);
      const result = await pi.exec(join(dir, ".venv/bin/python"), [join(dir, "presence/status.py")], { signal, timeout: 8000 });
      let payload: any;
      try { payload = JSON.parse(result.stdout); }
      catch { throw new Error("Presence unavailable; location unknown."); }
      return { content: [{ type: "text" as const, text: JSON.stringify(payload) }], details: payload };
    },
  });
  pi.registerTool({
    name: "operation_jarvis_plugs", label: "Operation JARVIS · Plugs",
    description: "Control Operation JARVIS household lights and Kasa plugs over the local network. List aliases if unclear; writes return verified state. Not TV media control.",
    parameters: Type.Object({
      action: StringEnum(["list", "status", "on", "off", "toggle"]),
      plug: text("Configured plug alias; required except for list."),
    }, { additionalProperties: false }),
    executionMode: "sequential",
    prepareArguments: preparePlugArguments,
    async execute(_id, p, signal, _update, ctx) {
      if (!["list", "status", "on", "off", "toggle"].includes(p.action)) throw new Error("Unsupported plug action");
      const args = [`plug-${p.action}`];
      if (p.action === "list") {
        if (p.plug !== undefined) throw new Error("list does not accept a plug");
      } else {
        const alias = required(p.plug, "plug");
        if (!/^[a-z][a-z0-9-]{0,63}$/.test(alias)) throw new Error("Use a configured plug alias, not an IP or path");
        args.push(alias);
      }
      return run(pi, ctx.cwd, args, signal, 75_000);
    },
  });

  pi.registerTool({
    name: "operation_jarvis_purifier", label: "Operation JARVIS · Purifier",
    description: "Read/control Operation JARVIS VeSync/Levoit air purifiers. list discovers devices; status-all refreshes all; set changes one device. Writes may take over a minute; never retry automatically.",
    parameters: Type.Object({
      action: StringEnum(["list", "status", "status-all", "set"]),
      purifier: text("Configured alias or unique device name; omit for default. No selector on list/status-all."),
      setting: Type.Optional(StringEnum(["power", "mode", "speed", "display", "child-lock", "light-detection", "auto-preference", "timer"])),
      value: text("set: on/off/toggle; mode auto/manual/sleep/pet; auto-preference default/quiet/efficient; timer clear."),
      level: integer(1, 4, "set speed: fan level 1–4."),
      minutes: integer(1, 1440, "set timer: minutes."),
      roomSize: integer(1, 10000, "set auto-preference: optional square feet."),
      retryCooldown: Type.Optional(Type.Boolean({ description: "Owner-authorized recovery status read only; never automatically." })),
    }, { additionalProperties: false }),
    executionMode: "sequential",
    async execute(_id, p, signal, _update, ctx) {
      if (!["list", "status", "status-all", "set"].includes(p.action)) throw new Error("Unsupported purifier action");
      if (p.retryCooldown && !["status", "status-all"].includes(p.action)) throw new Error("retryCooldown is only allowed for explicit status reads");
      if (["list", "status-all"].includes(p.action) && p.purifier) throw new Error("Collection actions reject a device selector");
      if (p.action !== "set" && [p.setting, p.value, p.level, p.minutes, p.roomSize].some(v => v !== undefined)) throw new Error("Settings require action=set");
      bounds(p.level, 1, 4, "level"); bounds(p.minutes, 1, 1440, "minutes"); bounds(p.roomSize, 1, 10000, "roomSize");
      const args = [`purifier-${p.action}`];
      if (p.retryCooldown) args.push("--retry-cooldown");
      if (p.purifier !== undefined) add(args, "--purifier", required(p.purifier, "purifier"));
      if (p.action === "set") {
        const setting = required(p.setting, "setting");
        add(args, "--level", p.level); add(args, "--minutes", p.minutes); add(args, "--room-size", p.roomSize);
        args.push(setting);
        if (p.value !== undefined) args.push(required(p.value, "value"));
      }
      return run(pi, ctx.cwd, args, signal, p.action === "set" ? 210_000 : 180_000);
    },
  });

  pi.registerTool({
    name: "operation_jarvis_media", label: "Operation JARVIS · Media",
    description: "Operation JARVIS Google Cast, Spotify Connect, and speech through household speakers/TV. Use status for playback, speak for aloud text; not electrical power or camera audio.",
    parameters: Type.Object({
      action: StringEnum(["status", "volume", "mute", "stop", "youtube", "play-url", "speak", "spotify-devices", "spotify", "spotify-pause", "spotify-next", "spotify-previous", "spotify-volume", "spotify-queue", "spotify-queue-add", "spotify-seek", "spotify-shuffle", "spotify-repeat"]),
      device: Type.Optional(StringEnum(["tv", "speakers"], { description: "Default TV for video/status/stop; speakers for speech/volume/mute/Spotify." })),
      text: text("speak: short text to say aloud."),
      query: text("youtube/spotify/spotify-queue-add: search text or media URL."),
      url: text("play-url: direct HTTP(S) media URL."),
      contentType: text("play-url: MIME type; default video/mp4."),
      level: integer(0, 100, "volume/spotify-volume: percent."),
      state: Type.Optional(StringEnum(["on", "off", "toggle"], { description: "mute defaults on; spotify-shuffle defaults toggle." })),
      spotifyUri: text("spotify/spotify-queue-add: Spotify URI or URL instead of query."),
      spotifyDeviceName: text("Exact Spotify Connect name instead of configured device."),
      spotifyType: Type.Optional(StringEnum(["track", "album", "playlist", "artist", "any"])),
      resume: Type.Optional(Type.Boolean({ description: "spotify: resume instead of selecting media." })),
      position: text("spotify-seek: timestamp such as 1:30 or 90s."),
      repeatState: Type.Optional(StringEnum(["off", "context", "track", "toggle"])),
      limit: integer(1, 100, "spotify-queue: maximum items; default 20."),
      enqueue: Type.Optional(Type.Boolean({ description: "youtube: queue instead of immediate playback." })),
    }, { additionalProperties: false }),
    executionMode: "sequential",
    async execute(_id, p, signal, _update, ctx) {
      bounds(p.level, 0, 100, "level"); bounds(p.limit, 1, 100, "limit");
      const args = [p.action === "speak" ? "speak" : `cast-${p.action}`];
      const defaultDevice = ["status", "stop", "youtube", "play-url"].includes(p.action) ? "tv" : "speakers";
      add(args, "--device", p.device ?? defaultDevice);
      if (p.action.startsWith("spotify")) add(args, "--spotify-device-name", p.spotifyDeviceName);
      switch (p.action) {
        case "status": case "spotify-devices": case "spotify-pause": case "spotify-next": case "spotify-previous": break;
        case "stop": args.push("--quit-app"); break;
        case "speak": args.push(required(p.text, "text")); break;
        case "volume": case "spotify-volume":
          if (p.level === undefined) throw new Error("level is required");
          args.push(String(p.level)); break;
        case "mute": args.push(p.state ?? "on"); break;
        case "youtube":
          if (p.enqueue) args.push("--enqueue");
          args.push(required(p.query, "query")); break;
        case "play-url": {
          const url = required(p.url, "url");
          if (!/^https?:\/\//i.test(url)) throw new Error("HTTP(S) media URL required");
          add(args, "--type", p.contentType ?? "video/mp4"); args.push(url); break;
        }
        case "spotify": case "spotify-queue-add":
          if (!p.query && !p.spotifyUri && !(p.action === "spotify" && p.resume)) throw new Error("query, spotifyUri or spotify resume=true required");
          add(args, "--spotify-uri", p.spotifyUri);
          if (p.action === "spotify") {
            if (p.resume) args.push("--resume");
            add(args, "--spotify-type", p.spotifyType);
          }
          if (p.query) args.push(required(p.query, "query"));
          break;
        case "spotify-queue": add(args, "--limit", p.limit); break;
        case "spotify-seek": args.push(required(p.position, "position")); break;
        case "spotify-shuffle": args.push(p.state ?? "toggle"); break;
        case "spotify-repeat": args.push(p.repeatState ?? "toggle"); break;
        default: throw new Error("Unsupported media action");
      }
      return run(pi, ctx.cwd, args, signal, p.action === "speak" ? 195_000 : 180_000);
    },
  });
  registerSecurity(pi);
}

// ---- Tapo security reads, L930-5 lighting and cloud automations ----

type Dependencies = { run?: SecurityRunner; directory?: (cwd: string) => string };
class ReauthenticationRequired extends Error {}
class SecurityReadFailure extends Error {
  constructor(readonly reason: string, readonly stage: "preflight" | "connection" | "state_read" | "unknown") { super(reason); }
}

const SAFE_FAILURE_REASONS = new Set([
  "device_busy", "sensor_missing_or_ambiguous", "device_identity_mismatch", "unknown_device",
  "unreachable", "authentication_failed", "timeout", "operation_failed", "dependency_unavailable",
  "private_credentials_unavailable", "invalid_device_registry", "network_or_local_io_error",
  "invalid_output", "output_limit", "worker_failed", "cancelled", "shared_snapshot_unavailable",
]);
const PREFLIGHT_FAILURES = new Set(["device_busy", "unknown_device", "invalid_device_registry", "private_credentials_unavailable"]);
const CONNECTION_FAILURES = new Set(["unreachable", "authentication_failed", "dependency_unavailable", "network_or_local_io_error", "device_identity_mismatch"]);
function failureStage(reason: string): "preflight" | "connection" | "state_read" | "unknown" {
  if (PREFLIGHT_FAILURES.has(reason)) return "preflight";
  if (CONNECTION_FAILURES.has(reason)) return "connection";
  if (["sensor_missing_or_ambiguous", "operation_failed", "invalid_output", "output_limit", "worker_failed"].includes(reason)) return "state_read";
  return "unknown";
}
function safeReason(value: unknown): string {
  return typeof value === "string" && SAFE_FAILURE_REASONS.has(value) ? value : "security_read_or_preflight_failed";
}
function runnerReason(error: unknown): string {
  const value = error instanceof Error ? error.message : "";
  return ({
    security_cancelled: "cancelled", security_timeout: "timeout", security_output_limit: "output_limit",
    security_launcher_unavailable: "worker_failed", security_invalid_output: "invalid_output",
  } as Record<string, string>)[value] ?? "security_read_or_preflight_failed";
}
function output(value: any, isError = false) {
  return { content: [{ type: "text" as const, text: JSON.stringify(value, null, 2) }], details: value, isError };
}

// Injectable only in offline tests, never through model arguments.
export function registerSecurity(pi: ExtensionAPI, deps: Dependencies = {}) {
  const run = deps.run ?? runSecurity;
  const directory = deps.directory ?? ((cwd: string) => join(operationDir(cwd), "security"));
  let busy = false;
  async function exclusive(fn: () => Promise<any>) {
    if (busy) return output({ result: "device_busy", automatic_retry: false }, true);
    busy = true;
    try { return await fn(); }
    catch (error) {
      if (error instanceof ReauthenticationRequired) return output({ result: "error", reason: "cloud_reauthentication_required", message: "Explicit TP-Link sign-in is required. With owner approval, use list with reauthenticate: true; this may trigger a login email.", automatic_retry: false }, true);
      // No raw subprocess, SDK, filesystem or private configuration exceptions.
      const reason = error instanceof SecurityReadFailure ? error.reason : runnerReason(error);
      const stage = error instanceof SecurityReadFailure ? error.stage : "unknown";
      return output({ result: "error", reason, stage, security_assessment: "not_assessed", automatic_retry: false }, true);
    } finally { busy = false; }
  }
  async function read(dir: string, args: string[], signal?: AbortSignal) {
    const result = await run(dir, args, signal);
    if (args[0] === "smart-actions" && result.payload.result === "error" && result.payload.reason === "cloud_reauthentication_required") throw new ReauthenticationRequired();
    if (result.code !== 0 || !["configured", "read_succeeded"].includes(result.payload.result)) {
      const reason = safeReason(result.payload.reason);
      const stage = ["preflight", "connection", "state_read"].includes(result.payload.stage) ? result.payload.stage : failureStage(reason);
      throw new SecurityReadFailure(reason, stage);
    }
    if (["status", "capabilities"].includes(args[0]) && result.payload.device !== args[1]) throw new SecurityReadFailure("device_identity_mismatch", "state_read");
    return projectSecurity(result.payload);
  }
  pi.registerTool({
    name: "operation_jarvis_security", label: "Operation JARVIS · Security",
    description: "Read Tapo security devices and control L930-5 lighting. devices lists aliases; status/capabilities reads one device. light-set controls strip power, brightness, HSV, white temperature, named effects, effect brightness and smooth transitions with readback. Read capabilities for supported settings/effect choices. Never retry uncertain writes. No camera/hub writes or media. Sensor snapshots do not prove freshness or home security.",
    parameters: Type.Object({
      action: StringEnum(["devices", "status", "capabilities", "light-set"]),
      setting: Type.Optional(StringEnum(["state", "brightness", "hsv", "color_temperature", "light_effect", "effect_brightness", "smooth_transitions", "smooth_transition_on", "smooth_transition_off"])),
      value: Type.Optional(Type.String({ maxLength: 64, description: "state/smooth_transitions: on/off; brightness: 0–100; hsv: H,S,V; color_temperature: 2500–6500 K; light_effect: exact capability choice (Off disables); effect_brightness: 1–100; smooth_transition_on/off: 0–60 seconds, device-dependent. Colour/effects may replace existing effects." })),
      device: Type.Optional(Type.String({ pattern: "^[a-z][a-z0-9-]{0,39}$", description: "Configured alias; required for status/capabilities." })),
    }, { additionalProperties: false }),
    executionMode: "sequential",
    async execute(_id, p, signal, _update, ctx) {
      return exclusive(async () => {
        if (p.action === "light-set") {
          const device = alias(p.device);
          const value = p.value;
          const valid = typeof value === "string" && (
            (["state", "smooth_transitions"].includes(p.setting!) && ["on", "off"].includes(value)) ||
            (p.setting === "light_effect" && /^[A-Za-z][A-Za-z '\-]{0,63}$/.test(value)) ||
            (p.setting === "color_temperature" && /^\d{4}$/.test(value) && Number(value) >= 2500 && Number(value) <= 6500) ||
            (p.setting === "effect_brightness" && /^\d{1,3}$/.test(value) && Number(value) >= 1 && Number(value) <= 100) ||
            (["smooth_transition_on", "smooth_transition_off"].includes(p.setting!) && /^\d{1,2}$/.test(value) && Number(value) <= 60) ||
            (p.setting === "brightness" && /^\d{1,3}$/.test(value) && Number(value) <= 100) ||
            (p.setting === "hsv" && /^\d{1,3},\d{1,3},\d{1,3}$/.test(value) && value.split(",").every((v, i) => Number(v) >= (i === 2 ? 1 : 0) && Number(v) <= (i === 0 ? 360 : 100))));
          if (!valid) return output({result: "error", reason: "invalid_lighting_value", writes_attempted: 0}, true);
          const dir = directory(ctx.cwd);
          const inventory = await read(dir, ["devices"], signal);
          if (inventory.devices?.[device]?.model !== "L930-5") return output({result: "error", reason: "light_strip_required", writes_attempted: 0}, true);
          if (signal?.aborted) return output({result: "cancelled", writes_attempted: 0});
          // The CLI independently enforces the model, authenticates and locks the device.
          // Once dispatched, any unverified result is uncertain and must not be replayed.
          try {
            const r = await run(dir, ["light-set", device, p.setting!, value!, "--confirm"], signal);
            const expected = ["state", "smooth_transitions"].includes(p.setting!) ? value === "on" : p.setting === "light_effect" ? value : p.setting === "hsv" ? value!.split(",").map(Number) : Number(value);
            if (r.code === 0 && r.payload.result === "verified" && r.payload.device === device && r.payload.model === "L930-5" && r.payload.setting === p.setting && JSON.stringify(r.payload.value) === JSON.stringify(expected)) {
              return output({result: "verified", device, setting: p.setting, value: expected, automatic_retry: false});
            }
          } catch { /* A timeout or malformed reply may follow delivery. */ }
          return output({result: "write_outcome_unknown", outcome: "unknown", automatic_retry: false, message: "Read current state; do not repeat the change automatically."}, true);
        }
        if (p.setting !== undefined || p.value !== undefined) throw new Error("unexpected_lighting_arguments");
        if (!["devices", "status", "capabilities"].includes(p.action)) throw new Error("unsupported_action");
        if (p.action === "devices" && p.device !== undefined) throw new Error("unexpected_device");
        const args = p.action === "devices" ? ["devices"] : [p.action, alias(p.device)];
        return output(await read(directory(ctx.cwd), args, signal));
      });
    },
  });
  pi.registerTool({
    name: "operation_jarvis_automations", label: "Operation JARVIS · Automations",
    description: "Manage Operation JARVIS Tapo CLOUD rules, including named security protocols: list/describe or enable/disable an automation. Not Pi cron jobs or shortcut execution. Enabling can cause immediate or later physical actions; disabling does not stop an already sounding alarm. Reauthenticate (list only) signs in and may send a login email; never retry uncertain writes.",
    parameters: Type.Object({
      action: StringEnum(["list", "describe", "enable", "disable"]),
      name: Type.Optional(Type.String({ minLength: 1, maxLength: 128, description: "Exact current rule name (case-insensitive); required except list. Discover with list, never invent a rule." })),
      reauthenticate: Type.Optional(Type.Boolean({ description: "Explicitly sign in to TP-Link and cache a session; list only, may send a login email. Never use automatically." })),
    }, { additionalProperties: false }),
    executionMode: "sequential",
    async execute(_id, p, signal, _update, ctx) {
      return exclusive(async () => {
        if (!["list", "describe", "enable", "disable"].includes(p.action)) throw new Error("unsupported_action");
        if (p.action === "list" && p.name !== undefined) throw new Error("unexpected_name");
        const dir = directory(ctx.cwd);
        if (p.reauthenticate && p.action !== "list") throw new Error("reauthentication_requires_list");
        const listing = await read(dir, ["smart-actions", "list", ...(p.reauthenticate ? ["--reauthenticate"] : [])], signal);
        if (p.action === "list") return output(listing);
        let target;
        try { target = resolveRule(listing, p.name); }
        catch { return output({ result: "error", reason: "rule_name_missing_or_ambiguous", automatic_retry: false }, true); }
        const description = await read(dir, ["smart-actions", "describe", target.ref], signal);
        // Bind the operation to the exact definition observed, including name and enabled state.
        if (!description.rule || description.rule.ref !== target.ref || description.rule.revision !== target.revision) return output({ result: "rule_changed", automatic_retry: false }, true);
        if (p.action === "describe") return output(description);
        if (target.kind !== "automation") return output({ result: "unsupported_rule_kind", message: "Only automation enable/disable is exposed; no shortcut execution." }, true);
        if (target.enabled === (p.action === "enable")) return output({ ...description, result: "unchanged", writes_attempted: 0 });
        // The CLI rereads and rejects stale revisions before sending at most one mutation; no server-atomic CAS.
        if (signal?.aborted) return output({ result: "cancelled", writes_attempted: 0 });
        try {
          const result = await run(dir, ["smart-actions", p.action, target.ref, "--revision", target.revision, "--confirm"], signal);
          const value = projectSecurity(result.payload);
          if (result.code === 3 || value.result === "write_outcome_unknown") return output({ ...value, result: "write_outcome_unknown", outcome: "unknown", automatic_retry: false,
            message: "Inspect current rule state and the CLI's private recovery backups before further action. Do not repeat." }, true);
          if (result.code !== 0 || !["write_verified", "unchanged"].includes(value.result)) return output({ ...value, result: "error", automatic_retry: false }, true);
          if (!value.rule || value.rule.ref !== target.ref || value.rule.enabled !== (p.action === "enable")) throw new Error("unverified_write");
          return output({ ...value, configuration_verified: true, physical_behavior: "not_verified", automatic_retry: false });
        } catch {
          // A timeout/cancel/malformed reply after invocation may follow a sent write.
          return output({ result: "write_outcome_unknown", outcome: "unknown", automatic_retry: false, security_assessment: "not_assessed",
            message: "Inspect current state and private CLI backups; do not repeat the change." }, true);
        }
      });
    },
  });
}
