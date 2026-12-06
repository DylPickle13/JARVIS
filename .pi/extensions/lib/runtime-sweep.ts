import { readdir, rm } from "node:fs/promises";
import { join } from "node:path";

function processIsAlive(pid: number): boolean {
  try {
    process.kill(pid, 0);
    return true;
  } catch (error: any) {
    return error?.code === "EPERM";
  }
}

/**
 * Remove sockets left behind by Pi processes that died without a clean
 * shutdown (kill -9, crash, tmux server restart). `pattern` must capture the
 * owning pid as group 1; files it does not match, and sockets whose owner is
 * still running, are never touched.
 */
export async function sweepDeadSockets(directory: string, pattern: RegExp): Promise<number> {
  let removed = 0;
  for (const name of await readdir(directory).catch(() => [] as string[])) {
    const pid = Number(pattern.exec(name)?.[1]);
    if (!Number.isInteger(pid) || pid <= 0 || processIsAlive(pid)) continue;
    await rm(join(directory, name), { force: true }).then(() => { removed += 1; }, () => {});
  }
  return removed;
}
