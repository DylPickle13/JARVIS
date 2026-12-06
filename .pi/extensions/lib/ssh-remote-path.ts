import { posix, win32 } from "node:path";

export type RemoteShellType = "posix" | "windows-cmd" | "windows-powershell";
export type RemotePathHost = {
  homeDir: string;
  defaultCwd: string;
  allowedCwdPrefixes: readonly string[];
  shellType: RemoteShellType;
};

const WINDOWS_DRIVE_PATH = /^[A-Za-z]:[\\/]/;
const HOME_PREFIXES = ["~/", "$HOME/", "~\\", "$HOME\\"];

function isWindows(host: RemotePathHost): boolean {
  return host.shellType !== "posix";
}

function expandHome(path: string, host: RemotePathHost): string {
  if (path === "~" || path === "$HOME") return host.homeDir;
  const prefix = HOME_PREFIXES.find((candidate) => path.startsWith(candidate));
  if (!prefix) return path;
  return `${host.homeDir}${isWindows(host) ? "\\" : "/"}${path.slice(prefix.length)}`;
}

/**
 * Expand `~`, resolve `.`/`..` and return a canonical absolute path in the
 * host's own syntax. Normalising before the prefix check is what stops
 * `~/../..` from escaping an allowed directory.
 */
export function normalizeRemotePath(rawPath: string, host: RemotePathHost): string {
  const path = String(rawPath ?? "").trim();
  if (!path) throw new Error("cwd is empty");
  if (/[\u0000-\u001F\u007F]/.test(path)) throw new Error("cwd contains unsupported control characters");
  const expanded = expandHome(path, host);

  if (isWindows(host)) {
    if (!WINDOWS_DRIVE_PATH.test(expanded)) throw new Error("cwd must be an absolute drive path such as C:\\Users\\name, or start with ~");
    if (expanded.includes('"')) throw new Error("cwd must not contain double quotes");
    const normalized = win32.normalize(expanded.replace(/\//g, "\\"));
    return normalized.length > 3 ? normalized.replace(/\\+$/, "") : normalized;
  }

  if (!expanded.startsWith("/")) throw new Error("cwd must be absolute or start with ~/ or $HOME/");
  const normalized = posix.normalize(expanded);
  return normalized.length > 1 ? normalized.replace(/\/+$/, "") : normalized;
}

/** Both arguments must already be normalised for `host`. Windows paths compare case-insensitively. */
export function isRemotePathWithin(path: string, prefix: string, host: RemotePathHost): boolean {
  const separator = isWindows(host) ? "\\" : "/";
  const [candidate, base] = isWindows(host) ? [path.toLowerCase(), prefix.toLowerCase()] : [path, prefix];
  return candidate === base || candidate.startsWith(base.endsWith(separator) ? base : `${base}${separator}`);
}

export function resolveRemoteCwd(host: RemotePathHost, rawCwd: unknown): string {
  const requested = typeof rawCwd === "string" ? rawCwd.trim() : "";
  const cwd = normalizeRemotePath(requested || host.defaultCwd, host);
  const prefixes = [...new Set(host.allowedCwdPrefixes.map((prefix) => normalizeRemotePath(prefix, host)))];
  if (!prefixes.some((prefix) => isRemotePathWithin(cwd, prefix, host))) {
    throw new Error(`cwd ${cwd} is outside the allowed SSH workspace for this host. Allowed prefixes: ${prefixes.join(", ")}`);
  }
  return cwd;
}
