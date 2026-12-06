import { randomUUID } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, renameSync, rmSync, utimesSync, writeFileSync } from "node:fs";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";

import { StringEnum } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

import { findAncestorFile, parseDotEnv } from "./lib/env";
import { execScoped, type ScopedExec } from "./lib/exec";
import { truncate } from "./lib/text";

const ACTIONS = ["call", "help", "schema", "calendar_events", "drive_download_folder", "raw", "auth"] as const;
const CALENDAR_WINDOWS = ["today", "tomorrow", "week", "upcoming"] as const;

// gws authenticates with its own OAuth store. Only GOOGLE_WORKSPACE_* overrides
// from .env are passed on, and only to the gws child: nothing is exported into
// Pi's environment, where every bash command would inherit it.
function gwsEnvironment(cwd: string): NodeJS.ProcessEnv {
  const dotenv = parseDotEnv(findAncestorFile(cwd, ".env"));
  const scoped = Object.fromEntries(Object.entries(dotenv).filter(([key, value]) => key.startsWith("GOOGLE_WORKSPACE_") && value));
  return { ...scoped, ...process.env };
}

function gwsExecutable(): string {
  const candidates = [process.env.GOOGLE_WORKSPACE_CLI_BIN, process.env.GWS_BIN, "/opt/homebrew/bin/gws", "/usr/local/bin/gws"];
  return candidates.find((candidate) => candidate && existsSync(candidate)) ?? "gws";
}

function redactText(text: string): string {
  return text
    .replace(/("(?:key|apiKey|api_key|developerKey|access_token|refresh_token|token|client_secret)"\s*:\s*")[^"]+(")/gi, "$1<redacted>$2")
    .replace(/((?:key|api_key|apiKey|developerKey|access_token|refresh_token|token|client_secret)=)[^&\s]+/gi, "$1<redacted>");
}

function shellQuote(value: string): string {
  if (/^[A-Za-z0-9_/@%+=:,./-]+$/.test(value)) return value;
  return `'${value.replace(/'/g, `'\\''`)}'`;
}

function commandText(args: string[]): string {
  return ["gws", ...args.map((arg) => shellQuote(redactText(arg)))].join(" ");
}

function splitShellWords(input: string): string[] {
  const words: string[] = [];
  let current = "";
  let quote: "'" | '"' | undefined;
  let escaping = false;
  for (const char of input) {
    if (escaping) { current += char; escaping = false; }
    else if (char === "\\" && quote !== "'") escaping = true;
    else if (quote) { if (char === quote) quote = undefined; else current += char; }
    else if (char === "'" || char === '"') quote = char;
    else if (/\s/.test(char)) { if (current) { words.push(current); current = ""; } }
    else current += char;
  }
  if (quote) throw new Error("Unclosed quote in command string");
  if (current) words.push(current);
  return words;
}

function resolvePath(cwd: string, pathValue: string): string {
  if (pathValue.startsWith("~")) return resolve(pathValue.replace(/^~(?=\/|$)/, process.env.HOME ?? ""));
  return resolve(cwd, pathValue);
}

/**
 * Earlier schemas accepted several spellings per parameter. They are folded
 * into the canonical names here so the schema the model sees stays small while
 * calls written from older context still work. Validation runs afterwards.
 */
export function prepareGoogleArguments(raw: unknown): unknown {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return raw;
  try { return foldLegacyArguments(raw as Record<string, any>); }
  catch { return raw; } // validation reports anything still invalid
}

function foldLegacyArguments(raw: Record<string, any>): Record<string, any> {
  const p: Record<string, any> = { ...raw };
  const fold = (from: string, to: string) => {
    if (p[from] !== undefined && p[to] === undefined) p[to] = p[from];
    delete p[from];
  };
  delete p.product;
  fold("json", "body");
  fold("start", "timeMin");
  fold("end", "timeMax");
  fold("dest", "destination");
  if (typeof p.command === "string" && p.args === undefined) p.args = splitShellWords(p.command).filter((word, index) => !(index === 0 && word === "gws"));
  delete p.command;
  const legacyPath = [p.service, ...[p.resources ?? p.resource].flat(), ...[p.subresources ?? p.subresource].flat(), p.method]
    .filter((part) => typeof part === "string" && part.trim());
  if (p.path === undefined && legacyPath.length) p.path = legacyPath;
  for (const key of ["service", "resource", "resources", "subresource", "subresources", "method"]) delete p[key];
  if (typeof p.path === "string") p.path = p.path.includes(" ") ? splitShellWords(p.path) : p.path.split(".").filter(Boolean);
  if (p.action === "drive_download_folder") {
    fold("fileId", "folderId");
    fold("id", "folderId");
    fold("name", "folderName");
  }
  if (["status", "services"].includes(p.action)) p.action = "help";
  if (p.action === "api" || p.action === undefined) p.action = p.args ? "raw" : p.target ? "schema" : p.path ? "call" : "help";
  return p;
}

function toRfc3339(value: unknown, boundary: "start" | "end"): string | undefined {
  const text = String(value ?? "").trim();
  if (!text) return undefined;
  const dateOnly = text.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (dateOnly) {
    const [year, month, day] = [Number(dateOnly[1]), Number(dateOnly[2]) - 1, Number(dateOnly[3])];
    const date = boundary === "start" ? new Date(year, month, day, 0, 0, 0, 0) : new Date(year, month, day, 23, 59, 59, 999);
    return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
  }
  const parsed = new Date(text);
  return Number.isNaN(parsed.getTime()) ? text : parsed.toISOString();
}

function calendarWindow(when: unknown, now = new Date()): { timeMin?: string; timeMax?: string } {
  const value = String(when ?? "").trim().toLowerCase();
  if (!value) return {};
  const dayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 0, 0, 0, 0);
  const dayEnd = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 23, 59, 59, 999);
  const shift = (date: Date, days: number) => { const copy = new Date(date); copy.setDate(copy.getDate() + days); return copy; };
  if (value === "today") return { timeMin: dayStart.toISOString(), timeMax: dayEnd.toISOString() };
  if (value === "tomorrow") return { timeMin: shift(dayStart, 1).toISOString(), timeMax: shift(dayEnd, 1).toISOString() };
  if (value === "week") return { timeMin: now.toISOString(), timeMax: shift(now, 7).toISOString() };
  if (value === "upcoming") return { timeMin: now.toISOString() };
  // A silently ignored window would return the wrong events with no warning.
  throw new Error(`Unknown calendar window "${value}". Use ${CALENDAR_WINDOWS.join(", ")}, or timeMin/timeMax.`);
}

function calendarParams(p: any, base: Record<string, any>): Record<string, any> {
  const out: Record<string, any> = { ...base };
  for (const key of ["calendarId", "timeZone", "q", "maxResults"]) if (out[key] === undefined && p[key] !== undefined) out[key] = p[key];
  out.calendarId ??= "primary";
  out.timeMin = toRfc3339(out.timeMin ?? p.timeMin, "start");
  out.timeMax = toRfc3339(out.timeMax ?? p.timeMax, "end");
  if (out.timeMin === undefined && out.timeMax === undefined) Object.assign(out, calendarWindow(p.when));
  if (out.timeMin === undefined && out.timeMax === undefined) out.timeMin = new Date().toISOString();
  out.singleEvents ??= true;
  if (out.orderBy === undefined && out.singleEvents !== false) out.orderBy = "startTime";
  out.maxResults ??= 25;
  return Object.fromEntries(Object.entries(out).filter(([, value]) => value !== undefined));
}

export function buildWorkspaceArgs(p: any, cwd: string): string[] {
  const args = buildUncheckedArgs(p, cwd);
  const auth = args.indexOf("auth");
  if (auth >= 0 && args.indexOf("export", auth) > auth) throw new Error("`gws auth export` prints decrypted credentials and is blocked.");
  return args;
}

function buildUncheckedArgs(p: any, cwd: string): string[] {
  const action = String(p.action);
  if (action === "help") return [...(Array.isArray(p.path) ? p.path.map(String) : []), "--help"];
  if (action === "schema") {
    const target = String(p.target || (Array.isArray(p.path) ? p.path.join(".") : "")).trim();
    if (!target) throw new Error("schema requires target, e.g. drive.files.list");
    return ["schema", target, ...(p.resolveRefs ? ["--resolve-refs"] : [])];
  }
  if (action === "auth") {
    const scopes = Array.isArray(p.scopes) ? p.scopes.map(String).join(",") : String(p.scopes ?? "").trim();
    return ["auth", ...(p.authAction ? [String(p.authAction)] : []), ...(scopes ? ["--scopes", scopes] : [])];
  }

  if (action === "raw") {
    if (!Array.isArray(p.args) || !p.args.length) throw new Error("raw requires args");
    return p.args.map(String);
  }

  let args: string[];
  if (action === "calendar_events") {
    args = ["calendar", "events", "list"];
  } else if (action === "call") {
    args = Array.isArray(p.path) ? p.path.map(String).filter(Boolean) : [];
    if (args.length < 2) throw new Error("call requires path, e.g. ['drive','files','list']");
  } else {
    throw new Error(`Unsupported workspace action: ${action}`);
  }

  let params: Record<string, any> = { ...(p.fields ? { fields: p.fields } : {}), ...(p.params ?? {}) };
  if (args.slice(0, 3).join(" ") === "calendar events list") params = calendarParams(p, params);
  if (Object.keys(params).length) args.push("--params", JSON.stringify(params));
  if (p.body !== undefined && p.body !== null && p.body !== "") args.push("--json", typeof p.body === "string" ? p.body : JSON.stringify(p.body));
  if (p.format) args.push("--format", String(p.format));
  if (p.pageAll) args.push("--page-all");
  if (p.pageLimit !== undefined) args.push("--page-limit", String(p.pageLimit));
  if (p.dryRun) args.push("--dry-run");
  if (p.upload) args.push("--upload", resolvePath(cwd, String(p.upload)));
  if (p.uploadContentType) args.push("--upload-content-type", String(p.uploadContentType));
  if (p.output) {
    const output = resolvePath(cwd, String(p.output));
    mkdirSync(dirname(output), { recursive: true });
    args.push("--output", output);
  }
  return args;
}

function timeoutMs(p: any): number {
  const seconds = Number(p.timeout);
  return (Number.isFinite(seconds) && seconds > 0 ? seconds : 300) * 1000;
}

// --- Drive folder download ---------------------------------------------------

const DRIVE_FOLDER_MIME = "application/vnd.google-apps.folder";
const DRIVE_GOOGLE_APPS_PREFIX = "application/vnd.google-apps.";
const DRIVE_EXPORTS: Record<string, [string, string]> = {
  "application/vnd.google-apps.document": ["application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"],
  "application/vnd.google-apps.spreadsheet": ["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"],
  "application/vnd.google-apps.presentation": ["application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx"],
  "application/vnd.google-apps.drawing": ["image/png", ".png"],
  "application/vnd.google-apps.script": ["application/vnd.google-apps.script+json", ".json"],
};

type DriveItem = { id: string; name: string; mimeType: string; modifiedTime?: string; size?: string; webViewLink?: string; rel?: string; localPath?: string };
type Gws = { cwd: string; run: (args: string[]) => Promise<string>; json: (args: string[]) => Promise<any> };

function safeDriveName(name: string): string {
  const cleaned = String(name || "unnamed").replace(/\//g, "_").replace(/\0/g, "");
  return !cleaned || cleaned === "." || cleaned === ".." ? `_${cleaned || "unnamed"}` : cleaned;
}

function isPathWithin(parent: string, child: string): boolean {
  const rel = relative(resolve(parent), resolve(child));
  return rel === "" || !(rel === ".." || rel.startsWith("../") || isAbsolute(rel));
}

function relativeTo(cwd: string, pathValue: string): string {
  return relative(resolve(cwd), resolve(pathValue)) || ".";
}

function uniqueRelPath(baseRel: string, id: string, used: Set<string>): string {
  let candidate = baseRel;
  for (let n = 1; used.has(candidate); n += 1) candidate = n === 1 ? `${baseRel} (${id})` : `${baseRel} (${id}-${n})`;
  used.add(candidate);
  return candidate;
}

function uniqueLocalPath(pathValue: string): string {
  let candidate = pathValue;
  for (let n = 1; existsSync(candidate); n += 1) candidate = n === 1 ? `${pathValue}.duplicate` : `${pathValue}.duplicate-${n}`;
  return candidate;
}

function createGws(exec: ScopedExec, cwd: string, timeout: number, signal?: AbortSignal): Gws {
  const env = gwsEnvironment(cwd);
  const run = async (args: string[]) => {
    const result = await exec(gwsExecutable(), args, { cwd, env, signal, timeout });
    if (result.code !== 0) throw new Error(`gws failed (exit ${result.code}): ${commandText(args)}\n${truncate(redactText(result.stderr || result.stdout || "No output"), 4000)}`);
    return result.stdout;
  };
  const json = async (args: string[]) => {
    const text = (await run(args)).trim();
    try { return JSON.parse(text || "{}"); }
    catch (error: any) { throw new Error(`Could not parse ${commandText(args)} as JSON: ${String(error?.message ?? error)}\n${truncate(redactText(text), 2000)}`); }
  };
  return { cwd, run, json };
}

async function resolveDriveFolder(gws: Gws, folderId: string, folderName: string): Promise<DriveItem> {
  if (folderId) {
    const metadata = await gws.json(["drive", "files", "get", "--params", JSON.stringify({ fileId: folderId, fields: "id,name,mimeType,modifiedTime,webViewLink", supportsAllDrives: true })]);
    if (metadata.mimeType !== DRIVE_FOLDER_MIME) throw new Error(`Drive file ${folderId} is not a folder (mimeType=${metadata.mimeType ?? "unknown"})`);
    return metadata;
  }
  const escaped = folderName.replace(/\\/g, "\\\\").replace(/'/g, "\\'");
  const data = await gws.json(["drive", "files", "list", "--params", JSON.stringify({
    q: `name = '${escaped}' and mimeType = '${DRIVE_FOLDER_MIME}' and trashed = false`,
    spaces: "drive", fields: "files(id,name,mimeType,modifiedTime,webViewLink),nextPageToken", pageSize: 10,
    supportsAllDrives: true, includeItemsFromAllDrives: true,
  })]);
  const files: DriveItem[] = Array.isArray(data.files) ? data.files : [];
  if (!files.length) throw new Error(`No non-trashed Drive folder found with exact name ${JSON.stringify(folderName)}`);
  if (files.length > 1) throw new Error(`Multiple Drive folders are named ${JSON.stringify(folderName)}; rerun with folderId. Matches: ${files.map((file) => `${file.name} (${file.id})`).join(", ")}`);
  return files[0];
}

async function collectDriveFolder(gws: Gws, folderId: string, parentRel: string, rows: DriveItem[], used: Set<string>): Promise<void> {
  const children: DriveItem[] = [];
  let pageToken: string | undefined;
  do {
    const data = await gws.json(["drive", "files", "list", "--params", JSON.stringify({
      q: `'${folderId}' in parents and trashed = false`, spaces: "drive",
      fields: "files(id,name,mimeType,modifiedTime,size,webViewLink),nextPageToken", pageSize: 1000,
      supportsAllDrives: true, includeItemsFromAllDrives: true, ...(pageToken ? { pageToken } : {}),
    })]);
    if (Array.isArray(data.files)) children.push(...data.files);
    pageToken = data.nextPageToken;
  } while (pageToken);
  children.sort((a, b) => Number(a.mimeType !== DRIVE_FOLDER_MIME) - Number(b.mimeType !== DRIVE_FOLDER_MIME) || safeDriveName(a.name).localeCompare(safeDriveName(b.name)));
  for (const child of children) {
    const baseRel = parentRel ? `${parentRel}/${safeDriveName(child.name)}` : safeDriveName(child.name);
    child.rel = uniqueRelPath(baseRel, child.id, used);
    rows.push(child);
    if (child.mimeType === DRIVE_FOLDER_MIME) await collectDriveFolder(gws, child.id, child.rel, rows, used);
  }
}

/** Download one file below `root`; returns the path it was written to. */
async function downloadDriveItem(gws: Gws, root: string, item: DriveItem): Promise<string> {
  let outputPath = resolve(root, item.rel!);
  mkdirSync(dirname(outputPath), { recursive: true });
  if (item.mimeType?.startsWith(DRIVE_GOOGLE_APPS_PREFIX)) {
    const [exportMime, extension] = DRIVE_EXPORTS[item.mimeType] ?? ["application/pdf", ".pdf"];
    if (!outputPath.toLowerCase().endsWith(extension)) outputPath = `${outputPath}${extension}`;
    outputPath = uniqueLocalPath(outputPath);
    const params = JSON.stringify({ fileId: item.id, mimeType: exportMime });
    if (exportMime.includes("json")) writeFileSync(outputPath, await gws.run(["drive", "files", "export", "--params", params]), "utf8");
    else await gws.run(["drive", "files", "export", "--params", params, "--output", relativeTo(gws.cwd, outputPath)]);
  } else {
    outputPath = uniqueLocalPath(outputPath);
    const params = JSON.stringify({ fileId: item.id, alt: "media", supportsAllDrives: true });
    // gws prints JSON media to stdout even with --output; write those ourselves.
    if (item.mimeType === "application/json") writeFileSync(outputPath, await gws.run(["drive", "files", "get", "--params", params]), "utf8");
    else await gws.run(["drive", "files", "get", "--params", params, "--output", relativeTo(gws.cwd, outputPath)]);
  }
  if (item.modifiedTime) {
    const time = new Date(item.modifiedTime);
    if (!Number.isNaN(time.getTime())) try { utimesSync(outputPath, time, time); } catch { /* best-effort metadata */ }
  }
  return outputPath;
}

/** overwrite may only replace a directory that is not under version control. */
async function assertReplaceable(exec: ScopedExec, cwd: string, destination: string): Promise<void> {
  if (existsSync(join(destination, ".git"))) throw new Error(`Refusing to replace a git repository: ${destination}`);
  const tracked = await exec("git", ["ls-files", "-z", "--", destination], { cwd, timeout: 20_000 }).catch(() => undefined);
  if (tracked?.code === 0 && tracked.stdout.length > 0) {
    throw new Error(`Refusing to replace ${relativeTo(cwd, destination)}: it contains version-controlled files. Choose a destination that only holds a previous download.`);
  }
}

/** Never delete the previous copy: move it to the Trash, or aside if that fails. */
async function retirePrevious(exec: ScopedExec, cwd: string, destination: string): Promise<string> {
  const trashed = await exec("trash", [destination], { cwd, timeout: 60_000 }).catch(() => undefined);
  if (trashed?.code === 0 && !existsSync(destination)) return "the previous copy was moved to the Trash";
  const aside = `${destination}.replaced-${new Date().toISOString().replace(/[:.]/g, "-")}`;
  renameSync(destination, aside);
  return `the previous copy was kept at ${relativeTo(cwd, aside)}`;
}

async function runDriveDownloadFolder(exec: ScopedExec, cwd: string, p: any, signal?: AbortSignal, onUpdate?: (update: any) => void) {
  const report = (text: string) => onUpdate?.({ content: [{ type: "text", text }] });
  const details: Record<string, any> = { ok: false, action: "drive_download_folder" };
  try {
    const folderId = String(p.folderId ?? "").trim();
    const folderName = String(p.folderName ?? "").trim();
    if (!folderId && !folderName) throw new Error("drive_download_folder requires folderId (preferred) or an exact folderName");
    const gws = createGws(exec, cwd, timeoutMs(p), signal);
    const folder = await resolveDriveFolder(gws, folderId, folderName);

    const destination = resolvePath(cwd, String(p.destination ?? folder.name).trim());
    if (!isPathWithin(cwd, destination)) throw new Error(`Destination must be inside the current working directory. cwd=${cwd}; destination=${destination}`);
    if (resolve(destination) === resolve(cwd)) throw new Error("Destination must be a child directory of the current working directory.");
    const replacing = existsSync(destination) && readdirSync(destination).length > 0;
    if (replacing && !p.overwrite) throw new Error(`Destination exists and is not empty: ${destination}. Pass overwrite:true to replace it.`);
    if (replacing) await assertReplaceable(exec, cwd, destination);

    const dryRun = Boolean(p.dryRun);
    report(`Listing Drive folder ${folder.name} (${folder.id}) recursively${dryRun ? " for dry run" : ""}...`);
    const rows: DriveItem[] = [];
    await collectDriveFolder(gws, folder.id, "", rows, new Set<string>());
    const folders = rows.filter((row) => row.mimeType === DRIVE_FOLDER_MIME);
    const files = rows.filter((row) => row.mimeType !== DRIVE_FOLDER_MIME);
    const where = relativeTo(cwd, destination);
    Object.assign(details, { dryRun, folder, destination: where, fileCount: files.length, folderCount: folders.length, manifest: Boolean(p.manifest), replacing });
    if (dryRun) {
      details.ok = true;
      const note = replacing ? " The existing directory would be moved to the Trash once the download succeeds." : "";
      return { content: [{ type: "text" as const, text: `Dry run: would download ${files.length} files and create ${folders.length} folders from ${folder.name} (${folder.id}) to ${where}. Nothing was written.${note}` }], details };
    }

    // Replacement downloads into a sibling first. The existing directory is only
    // retired after every file has arrived, so a failure leaves it untouched.
    const root = replacing ? `${destination}.partial-${randomUUID().slice(0, 8)}` : destination;
    try {
      mkdirSync(root, { recursive: true });
      for (const item of folders) mkdirSync(resolve(root, item.rel!), { recursive: true });
      report(`Downloading ${files.length} files from ${folder.name} to ${where}...`);
      for (const [index, item] of files.entries()) {
        const written = await downloadDriveItem(gws, root, item);
        item.localPath = relativeTo(cwd, resolve(destination, relative(root, written)));
        if ((index + 1) % 10 === 0 || index + 1 === files.length) report(`Downloaded ${index + 1}/${files.length} files from ${folder.name}`);
      }
      if (p.manifest) {
        writeFileSync(resolve(root, ".drive-download-manifest.json"), JSON.stringify({ sourceFolder: folder, downloadedAt: new Date().toISOString(), folderCount: folders.length, fileCount: files.length, items: rows }, null, 2), "utf8");
      }
    } catch (error) {
      if (replacing) rmSync(root, { recursive: true, force: true });
      throw error;
    }
    let replaced = "";
    if (replacing) {
      replaced = ` It replaced an existing directory; ${await retirePrevious(exec, cwd, destination)}.`;
      renameSync(root, destination);
    }
    details.ok = true;
    return { content: [{ type: "text" as const, text: `Downloaded ${files.length} files and ${folders.length} folders from ${folder.name} (${folder.id}) to ${where}.${replaced}` }], details };
  } catch (error: any) {
    details.error = redactText(String(error?.message ?? error));
    return { content: [{ type: "text" as const, text: `Google Workspace drive_download_folder failed.\n\n${details.error}` }], details, isError: true };
  }
}

async function runWorkspace(exec: ScopedExec, cwd: string, p: any, signal?: AbortSignal, onUpdate?: (update: any) => void) {
  const action = String(p.action);
  let args: string[] = [];
  try {
    args = buildWorkspaceArgs(p, cwd);
    onUpdate?.({ content: [{ type: "text", text: `Running Google Workspace: ${commandText(args)}` }] });
    const result = await exec(gwsExecutable(), args, { cwd, env: gwsEnvironment(cwd), signal, timeout: timeoutMs(p) });
    const stdout = redactText(result.stdout.trim());
    const stderr = redactText(result.stderr.trim());
    let output = stdout || stderr || (result.code === 0 ? "OK" : "No output");
    if (p.pretty) try { output = JSON.stringify(JSON.parse(output), null, 2); } catch { /* not JSON */ }
    const ok = result.code === 0;
    return {
      content: [{ type: "text" as const, text: `Google Workspace ${action} ${ok ? "succeeded" : `failed (exit ${result.code})`}.\nCommand: ${commandText(args)}\n\n${truncate(output, 20_000)}` }],
      details: { ok, action, command: ["gws", ...args.map(redactText)], code: result.code, stdout, stderr },
      isError: !ok,
    };
  } catch (error: any) {
    const message = redactText(String(error?.message ?? error));
    return {
      content: [{ type: "text" as const, text: `Google Workspace ${action} failed before execution.${args.length ? `\nCommand: ${commandText(args)}` : ""}\n\n${message}` }],
      details: { ok: false, action, error: message },
      isError: true,
    };
  }
}

function execute(exec: ScopedExec, cwd: string, params: any, signal?: AbortSignal, onUpdate?: (update: any) => void) {
  return params.action === "drive_download_folder"
    ? runDriveDownloadFolder(exec, cwd, params, signal, onUpdate)
    : runWorkspace(exec, cwd, params, signal, onUpdate);
}

const optional = { string: (description: string) => Type.Optional(Type.String({ description })), boolean: (description: string) => Type.Optional(Type.Boolean({ description })) };

export function registerGoogleWorkspace(pi: ExtensionAPI, exec: ScopedExec = execScoped) {
  pi.registerTool({
    name: "google_workspace",
    label: "Google Workspace",
    description: "Google Workspace (Calendar, Gmail, Drive, Docs, Sheets) through the gws CLI.",
    parameters: Type.Object({
      action: StringEnum(ACTIONS, { description: "call=API method by path; help/schema=discovery; calendar_events; drive_download_folder; raw=gws args; auth." }),
      path: Type.Optional(Type.Array(Type.String(), { description: "call/help: gws path, e.g. ['drive','files','list']." })),
      params: Type.Optional(Type.Record(Type.String(), Type.Any(), { description: "Query/path parameters. No API keys." })),
      body: Type.Optional(Type.Any({ description: "Request body." })),
      fields: optional.string("Partial-response fields."),
      target: optional.string("schema: dotted method, e.g. drive.files.list."),
      resolveRefs: optional.boolean("schema: resolve $refs."),
      calendarId: optional.string("calendar_events: default primary."),
      when: Type.Optional(StringEnum(CALENDAR_WINDOWS, { description: "calendar_events window when timeMin/timeMax are omitted." })),
      timeMin: optional.string("Start: RFC 3339 or YYYY-MM-DD."),
      timeMax: optional.string("End: RFC 3339 or YYYY-MM-DD."),
      timeZone: optional.string("Response time zone."),
      q: optional.string("calendar_events: free-text filter."),
      maxResults: Type.Optional(Type.Number({ description: "calendar_events: default 25." })),
      pageAll: optional.boolean("Follow every page."),
      pageLimit: Type.Optional(Type.Number({ description: "Maximum pages." })),
      format: Type.Optional(StringEnum(["json", "table", "yaml", "csv"] as const)),
      upload: optional.string("Local file to upload."),
      uploadContentType: optional.string("Upload MIME type."),
      output: optional.string("Write the response body to this local path."),
      folderId: optional.string("drive_download_folder: Drive folder ID (preferred)."),
      folderName: optional.string("drive_download_folder: exact folder name when the ID is unknown."),
      destination: optional.string("drive_download_folder: local directory under cwd; default the folder name."),
      overwrite: optional.boolean("drive_download_folder: replace a non-empty destination (old copy goes to the Trash)."),
      manifest: optional.boolean("drive_download_folder: also write .drive-download-manifest.json."),
      dryRun: optional.boolean("Validate or count without writing."),
      args: Type.Optional(Type.Array(Type.String(), { description: "raw: gws arguments." })),
      authAction: optional.string("auth: subcommand, e.g. status."),
      scopes: Type.Optional(Type.Union([Type.String(), Type.Array(Type.String())], { description: "auth: scopes." })),
      timeout: Type.Optional(Type.Number({ description: "Seconds; default 300." })),
      pretty: optional.boolean("Pretty-print JSON output."),
    }, { additionalProperties: false }),
    prepareArguments: prepareGoogleArguments,
    async execute(_toolCallId, params, signal, onUpdate, ctx) {
      return execute(exec, ctx.cwd, params, signal, onUpdate);
    },
  });

  pi.registerCommand("google_workspace", {
    description: "Run gws directly: /google_workspace status | /google_workspace drive files list --params '{\"pageSize\":2}'",
    handler: async (args, ctx) => {
      try {
        const words = splitShellWords(args.trim()).filter((word, index) => !(index === 0 && ["workspace", "gws"].includes(word)));
        if (!words.length || words[0] === "status") {
          ctx.ui.notify(`google_workspace: gws=${gwsExecutable()}`, "info");
          return;
        }
        const result = await execute(exec, ctx.cwd, { action: "raw", args: words });
        ctx.ui.notify(String(result.content[0]?.text ?? "Done").slice(0, 4000), result.details?.ok === false ? "error" : "info");
      } catch (error: any) {
        ctx.ui.notify(`google_workspace error: ${String(error?.message ?? error)}`, "error");
      }
    },
  });
}

export default function googleWorkspace(pi: ExtensionAPI) { registerGoogleWorkspace(pi); }
