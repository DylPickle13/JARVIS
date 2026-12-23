import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { randomUUID } from "node:crypto";
import { join } from "node:path";

type BrowserLaunchMode = "managed" | "cdp" | "extension";

export type BrowserRecovery = {
  mode: "manual-only" | "observe-only" | "verified-only";
  state: "healthy" | "draining" | "verifying" | "blocked-needs-supervision";
  requiresSupervision: boolean;
  operations?: Array<{ operationId: string; action: string; outcome: "pending" | "completed" | "failed"; state: string; valueVerified: boolean }>;
};

export class BrowserRecoveryError extends Error {
  constructor(message: string, readonly recovery?: BrowserRecovery) {
    super(message);this.name = "BrowserRecoveryError";
  }
}

export type BrowserStatus = {
  protocolVersion: number;
  features?: string[];
  launchMode: BrowserLaunchMode;
  running: boolean;
  connected: boolean;
  port?: number;
  profileDir: string;
  profileDirectory?: string;
  cdpUrl?: string;
  automationWindow?: {
    dedicated: boolean;
    windowId?: string;
    title: string;
    anchorOpen: boolean;
    avoidsForegroundActivation: boolean;
    sessionOwnedTabsOnly: boolean;
  };
  daemon?: {
    host: string;
    port: number;
    tokenFile: string;
    connectedAt: string | null;
    lastError: string;
    connecting: boolean;
    recoveryCount?: number;
    resetCount?: number;
    connectionGeneration?: number;
    lastFailure?: { at: string; kind: string; action: string; sessionId: string | null; tabId: number | null } | null;
    lastReset?: { at: string; reason: string } | null;
    quarantined?: boolean;
    quarantine?: { at: string; reason: string } | null;
    inventoryStale?: boolean;
    recovery?: BrowserRecovery;
  };
  activeIndex: number;
  selectedTabId?: number | null;
  selectionMissing?: boolean;
  needsReselect?: boolean;
  sessionId?: string;
  pages: Array<{ index: number; tabId: number; url: string; title: string; controlledBy?: string | null; controlledByThisSession?: boolean; leaseExpiresAt?: number | null }>;
};

export type TargetParams = {
  selector?: string;
  text?: string;
  exact?: boolean;
  ref?: string;
  label?: string;
  role?: string;
  name?: string;
  nth?: number;
};

export type SnapshotResult = { url: string; title: string; tabId?: number; snapshot: string; chars: number; truncated: boolean };

export type ScreenshotResult = {
  data: string;
  mimeType: "image/png";
  width?: number;
  height?: number;
  url: string;
  title: string;
};

let projectEnvCache: Record<string, string> | null = null;

function projectEnv(): Record<string, string> {
  if (projectEnvCache) return projectEnvCache;
  projectEnvCache = {};
  const envPath = join(process.cwd(), ".env");
  if (!existsSync(envPath)) return projectEnvCache;
  for (const line of readFileSync(envPath, "utf8").split(/\r?\n/)) {
    const match = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/);
    if (!match || match[1].startsWith("#")) continue;
    let value = match[2];
    if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) value = value.slice(1, -1);
    projectEnvCache[match[1]] = value;
  }
  return projectEnvCache;
}

function envValue(name: string, fallback?: string): string | undefined {
  return process.env[name]?.trim() || projectEnv()[name]?.trim() || fallback;
}

function defaultProfileDir(): string {
  return envValue("PI_BROWSER_PROFILE_DIR", join(homedir(), "Library", "Application Support", "Google", "Chrome"))!;
}

function defaultProfileDirectory(): string | undefined {
  return envValue("PI_BROWSER_PROFILE_DIRECTORY");
}

function defaultDaemonUrl(): string {
  return envValue("PI_BROWSER_DAEMON_URL", "http://127.0.0.1:17322")!;
}

function defaultTokenFile(): string {
  return envValue("PI_BROWSER_DAEMON_TOKEN_FILE", join(homedir(), ".jarvis", "chrome-bridge.token"))!;
}

export class DaemonBrowserManager {
  readonly profileDir: string;
  readonly profileDirectory?: string;
  readonly cdpUrl: string;
  readonly daemonUrl: string;
  private readonly tokenFile: string;
  // Unique per live Pi client, even if two processes resume the same session file.
  readonly sessionId = randomUUID();
  private ready = false;
  private features: string[] = [];
  private queue: Promise<unknown> = Promise.resolve();

  constructor(daemonUrl = defaultDaemonUrl(), tokenFile = defaultTokenFile(), profileDir = defaultProfileDir(), profileDirectory = defaultProfileDirectory()) {
    this.daemonUrl = daemonUrl.replace(/\/+$/, "");
    this.tokenFile = tokenFile;
    this.profileDir = profileDir;
    this.profileDirectory = profileDirectory;
    this.cdpUrl = this.daemonUrl;
  }

  get currentLaunchMode(): BrowserLaunchMode {
    const override = envValue("PI_BROWSER_BACKEND");
    if (override === "extension" || override === "cdp") return override;
    try {
      const config = JSON.parse(readFileSync(join(homedir(), ".jarvis", "browser-backend.json"), "utf8"));
      if (config.backend === "extension") return "extension";
    } catch { /* The daemon reports configuration/startup errors. */ }
    return "cdp";
  }

  private token(): string {
    try {
      return readFileSync(this.tokenFile, "utf8").trim();
    } catch (error) {
      throw new Error(`Chrome bridge token not found at ${this.tokenFile}. Start the daemon first with: npm --prefix .pi/extensions/50-browser run daemon`, { cause: error });
    }
  }

  private request<T>(path: string, options: { method?: "GET" | "POST"; body?: unknown } = {}): Promise<T> {
    const run = async () => {
      if (!this.ready && path === "/close" && (options.body as {all?: boolean})?.all !== false) return undefined as T;
      if (!this.ready) {
        const status = await this.requestRaw<BrowserStatus>("/status");
        if (status.protocolVersion !== 2) throw new Error("Browser bridge needs the session-aware update/restart before controlling tabs.");
        this.ready = true;
        this.features = Array.isArray(status.features) ? status.features : [];
        if (path === "/status") return status as T;
      }
      const result = await this.requestRaw<T>(path, options);
      if (path === "/status") {
        const features = (result as BrowserStatus | undefined)?.features;
        this.features = Array.isArray(features) ? features : [];
      }
      return result;
    };
    const result = this.queue.then(run, run);
    this.queue = result.catch(() => undefined);
    return result;
  }

  private async requestRaw<T>(path: string, options: { method?: "GET" | "POST"; body?: unknown } = {}): Promise<T> {
    const response = await fetch(`${this.daemonUrl}${path}`, {
      method: options.method ?? "GET",
      headers: {
        authorization: `Bearer ${this.token()}`,
        "x-jarvis-browser-session": this.sessionId,
        ...(options.body === undefined ? {} : { "content-type": "application/json" }),
      },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    }).catch((error) => {
      throw new Error(`Chrome bridge daemon is not reachable at ${this.daemonUrl}. Start it with: npm --prefix .pi/extensions/50-browser run daemon`, { cause: error });
    });

    const payload = await response.json().catch(() => ({}));
    if (!response.ok || payload?.ok === false) throw new BrowserRecoveryError(payload?.error || `Chrome bridge request failed: HTTP ${response.status}`, payload?.recovery);
    return payload.result as T;
  }

  // New parameters must never reach an older bridge that would silently ignore
  // them (e.g. a ref-targeted type landing in whichever field has focus).
  async requireFeature(feature: string): Promise<void> {
    if (this.features.includes(feature)) return;
    await this.status();
    if (!this.features.includes(feature)) {
      throw new Error(`The running browser bridge does not support ${feature} yet (restart com.jarvis.browser-bridge). No action performed.`);
    }
  }

  async snapshot(params: { selector?: string; ref?: string; depth?: number; maxChars?: number; compact?: boolean; timeoutMs?: number }): Promise<SnapshotResult> {
    await this.requireFeature("snapshot-v1");
    return this.request("/snapshot", { method: "POST", body: params });
  }

  async open(url: string, newTab = false): Promise<{ url: string; title: string; index: number; tabId: number }> {
    return this.request("/open", { method: "POST", body: { url, newTab } });
  }

  async screenshot(options: { fullPage?: boolean; selector?: string; ref?: string; nth?: number; attachImage?: boolean }): Promise<ScreenshotResult> {
    return this.request("/screenshot", { method: "POST", body: options });
  }

  async extract(params: { selector?: string; maxText?: number; includeLinks?: boolean }): Promise<{ url: string; title: string; text: string; links?: Array<{ text: string; href: string }> }> {
    return this.request("/extract", { method: "POST", body: params });
  }

  async tabs(action: "list" | "switch" | "close" | "release", index?: number, tabId?: number): Promise<BrowserStatus> {
    return this.request("/tabs", { method: "POST", body: { action, index, tabId } });
  }

  async status(): Promise<BrowserStatus> {
    return this.request("/status");
  }

  async close(all = true): Promise<void> {
    await this.request("/close", { method: "POST", body: { all } });
  }

  async click(params: TargetParams & { x?: number; y?: number; button?: "left" | "right" | "middle"; clicks?: number }): Promise<{ x: number; y: number; url: string; title: string }> {
    return this.request("/click", { method: "POST", body: params });
  }

  async type(params: Omit<TargetParams, "text"> & { text: string; x?: number; y?: number; clear?: boolean; speed?: "fast" | "human"; delayMs?: number }): Promise<{ url: string; title: string; typedCharacters: number; valueFormatted?: boolean; focusMoved?: boolean }> {
    return this.request("/type", { method: "POST", body: params });
  }

  async upload(params: TargetParams & { path?: string; paths?: string[]; timeoutMs?: number }): Promise<{ url: string; title: string; files: string[]; method: "input" | "filechooser" }> {
    return this.request("/upload", { method: "POST", body: params });
  }

  async key(key: string, times?: number): Promise<{ url: string; title: string; times?: number }> {
    return this.request("/key", { method: "POST", body: times === undefined ? { key } : { key, times } });
  }

  async scroll(params: { direction?: "up" | "down" | "left" | "right"; amount?: number; x?: number; y?: number }): Promise<{ url: string; title: string; amount: number; direction: string; movedX?: number; movedY?: number; container?: "page" | "element" }> {
    return this.request("/scroll", { method: "POST", body: params });
  }

  async wait(params: { ms?: number; selector?: string; text?: string; loadState?: "load" | "domcontentloaded" | "networkidle"; timeoutMs?: number }): Promise<{ url: string; title: string }> {
    return this.request("/wait", { method: "POST", body: params });
  }
}
