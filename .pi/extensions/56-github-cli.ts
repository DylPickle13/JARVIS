import { existsSync, statSync } from "node:fs";
import { join, resolve } from "node:path";

import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Text } from "@earendil-works/pi-tui";
import { Type } from "typebox";

import { findAncestorFile, parseDotEnv } from "./lib/env";
import { execScoped, type ScopedExec } from "./lib/exec";
import { truncate } from "./lib/text";

type GithubCliParams = {
  args: string[];
  cwd?: string;
  stdin?: string;
  timeoutSeconds?: number;
  allowDangerous?: boolean;
};

const DEFAULT_ROOT = resolve(process.env.JARVIS_ROOT || process.cwd());
const DEFAULT_TIMEOUT_SECONDS = 120;
const MAX_TIMEOUT_SECONDS = 900;
const TOKEN_KEYS = ["GH_TOKEN", "GITHUB_TOKEN", "GITHUB_TOKEN_WRITE", "GITHUB_TOKEN_READ"] as const;
const TOKEN_LIKE = /\b(?:github_pat_[A-Za-z0-9_]+|gh[pousr]_[A-Za-z0-9_]{20,})\b/;
const TOKEN_LIKE_GLOBAL = new RegExp(TOKEN_LIKE.source, "g");

function cleanString(value: unknown): string {
  return String(value ?? "").replace(/\r\n?/g, "\n").trim();
}

function loadToken(cwd: string): { token: string; source: string } {
  for (const key of TOKEN_KEYS) {
    const value = process.env[key]?.trim();
    if (value) return { token: value, source: "process.env" };
  }
  const envPath = findAncestorFile(cwd, ".env") ?? join(DEFAULT_ROOT, ".env");
  const values = parseDotEnv(existsSync(envPath) ? envPath : undefined);
  for (const key of TOKEN_KEYS) {
    const value = values[key]?.trim();
    if (value && value !== "paste_your_github_token_here") return { token: value, source: envPath };
  }
  throw new Error(`No GitHub token found. Set GITHUB_TOKEN or GH_TOKEN in ${envPath} first.`);
}

function redact(text: string, token?: string): string {
  let output = String(text ?? "");
  if (token) output = output.split(token).join("[REDACTED_GITHUB_TOKEN]");
  return output.replace(TOKEN_LIKE_GLOBAL, "[REDACTED_GITHUB_TOKEN]");
}

function summarizeArgs(args: string[], token?: string): string {
  return args.map((arg) => {
    const redacted = redact(arg, token);
    return /\s/.test(redacted) ? JSON.stringify(redacted) : redacted;
  }).join(" ");
}

function normalizeCwd(rawCwd: unknown, ctxCwd: string): string {
  const cwd = resolve(cleanString(rawCwd) || ctxCwd || DEFAULT_ROOT);
  if (!existsSync(cwd)) throw new Error(`cwd does not exist: ${cwd}`);
  if (!statSync(cwd).isDirectory()) throw new Error(`cwd is not a directory: ${cwd}`);
  return cwd;
}

function validateArgs(args: unknown): string[] {
  if (!Array.isArray(args) || args.length === 0) {
    throw new Error("github_cli requires args, e.g. { args: [\"pr\", \"list\", \"--json\", \"number,title,url\"] }.");
  }
  const cleaned = args.map((arg) => String(arg));
  if (cleaned[0] === "gh" || cleaned[0].endsWith("/gh")) {
    throw new Error("github_cli args are CLI tokens after the `gh` binary; omit `gh` itself.");
  }
  for (const arg of cleaned) {
    if (/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/.test(arg)) throw new Error("github_cli args contain unsupported control characters.");
    if (TOKEN_LIKE.test(arg)) throw new Error("Do not pass GitHub tokens in github_cli args. Store the token in .env as GITHUB_TOKEN instead.");
    if (/^authorization\s*:/i.test(arg) || /^bearer\s+/i.test(arg)) {
      throw new Error("Do not pass Authorization/Bearer headers through github_cli args. The tool injects GH_TOKEN from .env.");
    }
  }
  return cleaned;
}

// ---------------------------------------------------------------------------
// Confirmation guard
//
// Reads and routine writes (create, comment, edit, review) run directly.
// Anything destructive, irreversible or security-sensitive needs
// allowDangerous:true, which the model may set only after the user confirms.
// This is a guard-rail against mistakes, not a sandbox: the agent also has bash.
// ---------------------------------------------------------------------------

const DESTRUCTIVE_VERBS = new Set([
  "delete", "remove", "merge", "archive", "unarchive", "rename", "transfer", "cancel", "disable",
  "delete-asset", "item-delete", "item-archive", "field-delete", "unlink",
]);
const NESTED_REPO_GROUPS = new Set(["deploy-key", "autolink"]);
const BLOCKED = "Blocked permanently";

/**
 * Non-option tokens in order: the command, its subcommands, then positionals.
 * Without gh's flag table we cannot know whether a bare flag such as `-R` or
 * `--web` takes the next token as its value, so callers check both readings
 * and treat the command as dangerous if either one is.
 */
function commandPaths(args: string[]): string[][] {
  const plain = args.filter((arg) => !arg.startsWith("-"));
  const valued: string[] = [];
  for (let i = 0; i < args.length; i += 1) {
    const arg = args[i];
    if (!arg.startsWith("-")) valued.push(arg);
    else if (!arg.includes("=") && (arg.startsWith("--") || arg.length === 2)) i += 1;
  }
  return [plain, valued].map((path) => path.map((token) => token.toLowerCase()));
}

const API_LONG_VALUE_FLAGS = new Set(["--header", "--jq", "--template", "--preview", "--cache", "--hostname"]);
type ApiRequest = { methods: string[]; fields: string[]; input: boolean };

/**
 * Read `gh api` flags the way gh (pflag) does. A value may be attached to a
 * short flag (-XDELETE), joined with "=" or given as the next argument, and
 * short flags may be clustered (-iXDELETE).
 */
function parseApiRequest(args: string[]): ApiRequest {
  const request: ApiRequest = { methods: [], fields: [], input: false };
  const take = (flag: "X" | "f" | "F", value: string | undefined) => {
    if (value === undefined) return;
    if (flag === "X") request.methods.push(value.toUpperCase());
    else request.fields.push(value);
  };
  for (let i = 0; i < args.length; i += 1) {
    const arg = args[i];
    if (arg.startsWith("--")) {
      const [name, inline] = arg.includes("=") ? [arg.slice(0, arg.indexOf("=")), arg.slice(arg.indexOf("=") + 1)] : [arg, undefined];
      const value = () => inline ?? args[++i];
      if (name === "--method") take("X", value());
      else if (name === "--field" || name === "--raw-field") take("f", value());
      else if (name === "--input") { request.input = true; value(); }
      else if (API_LONG_VALUE_FLAGS.has(name)) value();
      continue;
    }
    if (!/^-[A-Za-z]/.test(arg)) continue;
    for (let c = 1; c < arg.length; c += 1) {
      const flag = arg[c];
      if (flag === "i") continue; // --include is the only boolean short flag
      const rest = arg.slice(c + 1).replace(/^=/, "");
      const value = rest || args[++i];
      if (flag === "X" || flag === "f" || flag === "F") take(flag, value);
      break; // every other short flag (-H, -q, -t, -p) consumes a value too
    }
  }
  return request;
}

function apiReason(args: string[]): string | undefined {
  const request = parseApiRequest(args);
  if (request.input) return "GitHub API request sends a body from --input and may mutate state.";
  // If the method is given more than once, any write among them counts.
  const methods = request.methods.length ? request.methods : [request.fields.length ? "POST" : "GET"];
  const method = methods.find((candidate) => candidate !== "GET" && candidate !== "HEAD");
  if (!method) return undefined;
  if (method === "POST" && methods.every((candidate) => candidate === "POST") && args.some((arg) => arg.toLowerCase() === "graphql")) {
    // gh always POSTs GraphQL. A document we can read that contains no mutation is a query.
    const queries = request.fields.filter((field) => field.startsWith("query="));
    const readable = queries.length > 0 && queries.every((query) => !query.startsWith("query=@") && !/\bmutation\b/i.test(query));
    return readable ? undefined : "GraphQL request is a mutation or could not be inspected.";
  }
  return `Mutating GitHub API request: ${method}.`;
}

/** Why a command needs confirmation (or is blocked outright), or undefined when it may run. */
export function dangerousReason(args: string[]): string | undefined {
  const lower = args.map((arg) => arg.toLowerCase());
  if (lower.includes("--show-token")) return `${BLOCKED}: \`--show-token\` can print the GitHub token.`;
  const reasons = commandPaths(args).map((path) => pathReason(path, args, lower)).filter(Boolean) as string[];
  return reasons.find((reason) => reason.startsWith(BLOCKED)) ?? reasons[0];
}

function pathReason([command, sub, nested]: string[], args: string[], lower: string[]): string | undefined {
  if (!command) return undefined;
  if (command === "auth") {
    if (sub === "token") return `${BLOCKED}: \`gh auth token\` can print the GitHub token.`;
    if (sub && sub !== "status") return `${BLOCKED}: GitHub auth login/mutation commands. Use .env GH_TOKEN/GITHUB_TOKEN instead.`;
    return undefined;
  }

  if (command === "api") return apiReason(args);
  if (command === "search") return undefined; // positional search terms may be any word
  if (lower.includes("--delete-branch") || (command === "pr" && sub === "close" && lower.includes("-d"))) {
    return "Deletes a branch: --delete-branch.";
  }

  if (command === "extension" && sub && !["list", "search", "browse"].includes(sub)) {
    return `Installs or runs third-party code: gh extension ${sub}.`;
  }
  if (command === "alias" && sub && sub !== "list") return `Changes gh aliases, which can run shell commands: gh alias ${sub}.`;
  if (command === "config" && sub && !["get", "list"].includes(sub)) return `Changes local gh configuration: gh config ${sub}.`;

  const inRepoGroup = command === "repo" && NESTED_REPO_GROUPS.has(sub ?? "");
  const verb = inRepoGroup ? nested : sub;
  const label = ["gh", command, ...(inRepoGroup ? [sub] : []), verb].join(" ");
  if (!verb) return undefined;

  if (verb === "add" && (inRepoGroup ? sub === "deploy-key" : ["ssh-key", "gpg-key"].includes(command))) {
    return `Grants account or repository access: ${label}.`;
  }
  if (verb === "set" && ["secret", "variable"].includes(command)) return `Sensitive GitHub ${command} mutation: ${label}.`;
  if (command === "repo" && verb === "edit") return "Potentially destructive repo command: gh repo edit.";
  if (command === "repo" && verb === "sync" && lower.includes("--force")) return "Overwrites a branch: gh repo sync --force.";
  if (DESTRUCTIVE_VERBS.has(verb)) return `Destructive or irreversible GitHub command: ${label}.`;
  return undefined;
}

function timeoutMs(params: GithubCliParams, args: string[]): number {
  const explicit = params.timeoutSeconds;
  if (explicit !== undefined) {
    if (!Number.isFinite(explicit)) throw new Error("timeoutSeconds must be finite.");
    return Math.max(1, Math.min(Math.round(explicit), MAX_TIMEOUT_SECONDS)) * 1000;
  }
  const [command, sub] = commandPaths(args)[1];
  if (command === "release" || (command === "repo" && sub === "clone")) return 300_000;
  if (command === "api") return 90_000;
  return DEFAULT_TIMEOUT_SECONDS * 1000;
}

export function registerGithubCli(pi: ExtensionAPI, exec: ScopedExec = execScoped) {
  pi.registerTool({
    name: "github_cli",
    label: "GitHub CLI",
    description: "Run the GitHub CLI (`gh`) with args as tokens after the binary. The token comes from .env and is redacted; prompts are disabled. Destructive or irreversible commands need allowDangerous after explicit confirmation; token-printing and auth commands are blocked.",
    parameters: Type.Object({
      args: Type.Array(Type.String(), {
        minItems: 1,
        description: "Tokens after `gh`, e.g. ['pr','list','--json','number,title,url'] or ['api','/user/repos','--paginate'].",
      }),
      cwd: Type.Optional(Type.String({ description: "Working directory; default the Pi working directory." })),
      stdin: Type.Optional(Type.String({ description: "Standard input, e.g. for `gh api --input -`. No secrets." })),
      timeoutSeconds: Type.Optional(Type.Number({ description: `Default ${DEFAULT_TIMEOUT_SECONDS} (longer for clone/release); max ${MAX_TIMEOUT_SECONDS}.` })),
      allowDangerous: Type.Optional(Type.Boolean({ description: "Only after explicit user confirmation: delete, merge, archive, transfer, cancel, secrets, keys, extensions, API writes." })),
    }),
    executionMode: "sequential",
    async execute(_toolCallId, rawParams, signal, onUpdate, ctx) {
      const params = rawParams as GithubCliParams;
      const args = validateArgs(params.args);
      const cwd = normalizeCwd(params.cwd, ctx.cwd);
      const reason = dangerousReason(args);
      if (reason?.startsWith(BLOCKED)) throw new Error(reason);
      if (reason && params.allowDangerous !== true) {
        throw new Error(`${reason} Re-run only after explicit user confirmation with allowDangerous: true.`);
      }
      const { token, source } = loadToken(cwd);

      const commandSummary = summarizeArgs(args, token);
      onUpdate?.({ content: [{ type: "text", text: `Running gh ${commandSummary}...` }] });
      let result;
      try {
        result = await exec(process.env.JARVIS_GH_PATH || process.env.GH_PATH || "gh", args, {
          cwd,
          // The token reaches gh only; it is never exported to Pi's environment.
          env: { ...process.env, GH_TOKEN: token, GITHUB_TOKEN: token, GH_PROMPT_DISABLED: "1", GIT_TERMINAL_PROMPT: "0" },
          stdin: params.stdin,
          signal,
          timeout: timeoutMs(params, args),
        });
      } catch (error: any) {
        if (error?.code === "ENOENT") throw new Error("GitHub CLI `gh` is not installed or not on PATH. Install it with `brew install gh`.");
        throw error;
      }

      const stdout = redact(result.stdout.trim(), token);
      const stderr = redact(result.stderr.trim(), token);
      if (signal?.aborted) throw new Error("github_cli cancelled");
      if (result.killed) throw new Error(`github_cli timed out: gh ${commandSummary}`);
      if (result.code !== 0) throw new Error([stderr, stdout].filter(Boolean).join("\n").trim() || `gh exited with code ${result.code}`);

      const output = [stdout, stderr ? `stderr:\n${stderr}` : ""].filter(Boolean).join("\n").trim() || "gh completed with no output.";
      return {
        content: [{ type: "text" as const, text: truncate(output, 40_000) }],
        details: {
          ok: true,
          command: ["gh", ...args.map((arg) => redact(arg, token))],
          cwd,
          tokenSource: source,
          dangerous: Boolean(reason),
          dangerousReason: reason,
          stdout: truncate(stdout, 50_000),
          stderr: truncate(stderr, 20_000),
        },
      };
    },
    renderCall(args, theme) {
      const inputArgs = Array.isArray(args.args) ? args.args.map(String) : [];
      return new Text(`${theme.fg("toolTitle", "github_cli")} ${theme.fg("accent", summarizeArgs(inputArgs).slice(0, 120))}`, 0, 0);
    },
    renderResult(result, _options, theme) {
      const summary = Array.isArray(result.content)
        ? result.content.map((part: any) => part?.type === "text" ? String(part.text || "") : "[non-text]").join(" ")
        : "completed";
      return new Text(`${theme.fg("success", "✓ github_cli")} ${theme.fg("dim", summary.replace(/\s+/g, " ").slice(0, 120))}`, 0, 0);
    },
  });
}

export default function githubCli(pi: ExtensionAPI) { registerGithubCli(pi); }
