import { spawn } from "node:child_process";

export type ScopedExecResult = { code: number | null; stdout: string; stderr: string; killed: boolean };
export type ScopedExecOptions = {
  cwd?: string;
  /** Environment for this child only. Secrets placed here never enter Pi's own environment. */
  env?: NodeJS.ProcessEnv;
  stdin?: string;
  timeout?: number;
  signal?: AbortSignal;
  maxBuffer?: number;
};
export type ScopedExec = (command: string, args: string[], options?: ScopedExecOptions) => Promise<ScopedExecResult>;

/**
 * Run a command without a shell. Unlike pi.exec this accepts an environment, so
 * a credential can be handed to one child instead of being exported to every
 * process Pi starts afterwards (including the model's bash tool).
 */
export const execScoped: ScopedExec = (command, args, options = {}) => new Promise((resolve, reject) => {
  const child = spawn(command, args, { cwd: options.cwd, env: options.env ?? process.env, stdio: ["pipe", "pipe", "pipe"] });
  const maxBuffer = options.maxBuffer ?? 64 * 1024 * 1024;
  let stdout = "";
  let stderr = "";
  let bytes = 0;
  let killed = false;
  let settled = false;

  const kill = () => {
    if (killed) return;
    killed = true;
    child.kill("SIGTERM");
    setTimeout(() => child.kill("SIGKILL"), 1500).unref?.();
  };
  const timer = options.timeout ? setTimeout(kill, options.timeout) : undefined;
  const finish = (settle: () => void) => {
    if (settled) return;
    settled = true;
    if (timer) clearTimeout(timer);
    options.signal?.removeEventListener("abort", kill);
    settle();
  };
  if (options.signal?.aborted) kill();
  else options.signal?.addEventListener("abort", kill, { once: true });

  const collect = (append: (chunk: string) => void) => (chunk: string) => {
    bytes += Buffer.byteLength(chunk, "utf8");
    if (bytes > maxBuffer) kill();
    else append(chunk);
  };
  child.stdout.setEncoding("utf8");
  child.stderr.setEncoding("utf8");
  child.stdout.on("data", collect((chunk) => { stdout += chunk; }));
  child.stderr.on("data", collect((chunk) => { stderr += chunk; }));
  child.on("error", (error) => finish(() => reject(error)));
  child.on("close", (code) => finish(() => resolve({ code, stdout, stderr, killed })));
  child.stdin.on("error", () => { /* The child may exit before reading stdin. */ });
  if (options.stdin !== undefined) child.stdin.write(options.stdin);
  child.stdin.end();
});
