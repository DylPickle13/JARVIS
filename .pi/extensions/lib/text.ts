export function truncate(text: string, max = 12_000): string {
  return text.length > max ? `${text.slice(0, max)}\n… truncated …` : text;
}

export type TailResult = { text: string; truncated: boolean; totalLines: number; totalBytes: number; keptLines: number; keptBytes: number };

/**
 * Keep the end of command output, the way Pi's bash tool does: at most
 * `maxLines` lines and `maxBytes` UTF-8 bytes. The newest output is the part
 * that usually says whether a command worked.
 */
export function tailForModel(text: string, maxBytes = 50 * 1024, maxLines = 2000): TailResult {
  const totalBytes = Buffer.byteLength(text, "utf8");
  const lines = text.split("\n");
  const totalLines = lines.length;
  if (totalBytes <= maxBytes && totalLines <= maxLines) {
    return { text, truncated: false, totalLines, totalBytes, keptLines: totalLines, keptBytes: totalBytes };
  }
  const kept: string[] = [];
  let keptBytes = 0;
  for (let index = lines.length - 1; index >= 0 && kept.length < maxLines; index -= 1) {
    const lineBytes = Buffer.byteLength(lines[index], "utf8") + (kept.length ? 1 : 0);
    if (keptBytes + lineBytes > maxBytes) {
      // A single oversized final line: keep its end, on a character boundary.
      if (kept.length === 0) {
        const bytes = Buffer.from(lines[index], "utf8");
        let start = bytes.length - maxBytes;
        while (start < bytes.length && (bytes[start] & 0xc0) === 0x80) start += 1;
        kept.unshift(bytes.subarray(start).toString("utf8"));
        keptBytes = bytes.length - start;
      }
      break;
    }
    kept.unshift(lines[index]);
    keptBytes += lineBytes;
  }
  return { text: kept.join("\n"), truncated: true, totalLines, totalBytes, keptLines: kept.length, keptBytes };
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/**
 * Turn raw PTY bytes into readable text: drop escape sequences and other
 * control characters, and let a carriage return overwrite the line the way a
 * terminal would, so progress bars collapse to their final state.
 */
export function stripTerminalOutput(value: string): string {
  return value
    .replace(/\u001b\][^\u0007\u001b]*(?:\u0007|\u001b\\)/g, "")
    .replace(/\u001b\[[0-?]*[ -/]*[@-~]/g, "")
    .replace(/\u001b[()][0-2A-Z]/g, "")
    .replace(/\r+\n/g, "\n")
    .split("\n")
    .map((line) => {
      const segments = line.split("\r").filter((segment) => segment.length > 0);
      return segments.length ? segments[segments.length - 1] : "";
    })
    .join("\n")
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, "")
    .trimEnd();
}
