import { StringEnum } from "@earendil-works/pi-ai";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

import { truncate } from "../lib/text";
import type { DaemonBrowserManager as BrowserManager } from "./daemon-browser-manager";

const MouseButton = ["left", "right", "middle"] as const;
const TypeSpeed = ["fast", "human"] as const;
const ScrollDirection = ["up", "down", "left", "right"] as const;
const LoadState = ["load", "domcontentloaded", "networkidle"] as const;
const TabsAction = ["list", "switch", "close", "release"] as const;

let lastBrowserActionAt = 0;

async function pace(): Promise<void> {
  const minGap = Number(process.env.PI_BROWSER_MIN_ACTION_GAP_MS || 275);
  const elapsed = Date.now() - lastBrowserActionAt;
  if (elapsed < minGap) await new Promise((resolve) => setTimeout(resolve, minGap - elapsed));
  lastBrowserActionAt = Date.now();
}

function sleep(ms: number, signal: AbortSignal | undefined, label: string): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(new Error(`${label} cancelled`));
    const onAbort = () => {
      clearTimeout(timer);
      reject(new Error(`${label} cancelled`));
    };
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

function compactJson(value: unknown): string {
  return truncate(JSON.stringify(value, null, 2));
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

type Content = Array<{ type: "text"; text: string } | { type: "image"; data: string; mimeType: string }>;

// Optional post-action screenshot: one tool call instead of action + screenshot.
// A failed capture never hides the completed action's result.
async function appendScreenshot(browser: BrowserManager, wanted: boolean | undefined, content: Content, details: Record<string, unknown>) {
  if (!wanted) return;
  try {
    const shot = await browser.screenshot({});
    content.push({ type: "image", data: shot.data, mimeType: shot.mimeType });
    details.screenshot = { width: shot.width, height: shot.height };
  } catch (error) {
    content.push({ type: "text", text: `(Screenshot after the action failed: ${errorMessage(error)})` });
  }
}

const TargetFields = {
  ref: Type.Optional(Type.String({ description: "Element ref from the latest browser_snapshot, e.g. e12. Most reliable target." })),
  label: Type.Optional(Type.String({ description: "Form field label (getByLabel)." })),
  role: Type.Optional(Type.String({ description: "ARIA role (button, link, textbox, checkbox, radio, combobox, option...), usually with name." })),
  name: Type.Optional(Type.String({ description: "Accessible name to match with role." })),
  nth: Type.Optional(Type.Number({ description: "0-based index when the target matches several elements." })),
};

const ScreenshotField = Type.Optional(Type.Boolean({ description: "Also return a viewport screenshot after the action." }));

type TargetInput = { ref?: string; label?: string; role?: string; name?: string; nth?: number };

function usesNewTargets(params: TargetInput): boolean {
  return params.ref !== undefined || params.label !== undefined || params.role !== undefined || params.nth !== undefined;
}

// Browser tools share one selected tab and a FIFO bridge queue. Mutating tools pace
// before enqueueing, so parallel sibling calls could reorder (e.g. a screenshot or
// wait queued ahead of the click sent before it). Any sequential tool makes Pi run
// the whole assistant batch in source order.
const BROWSER_EXECUTION_MODE = "sequential" as const;

export function registerBrowserTools(pi: ExtensionAPI, getBrowser: (ctx: ExtensionContext) => BrowserManager) {
  pi.registerTool({
    name: "browser_status",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Status",
    description: "Return shared automation tabs, control leases, and this Pi session's selected tab. Other Pi sessions have independent selections.",
    parameters: Type.Object({}),
    async execute(_id, _params, _signal, _onUpdate, ctx) {
      const status = await getBrowser(ctx).status();
      return { content: [{ type: "text", text: compactJson(status) }], details: status };
    },
  });

  pi.registerTool({
    name: "browser_open",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Open",
    description: "Open a URL in this Pi session's selected automation tab, or create a new tab if none is selected. Other sessions can see tabs but cannot control your leased tabs. newTab creates another tab.",
    parameters: Type.Object({
      url: Type.String({ description: "URL or domain to open. Domains without a scheme are treated as https://." }),
      newTab: Type.Optional(Type.Boolean({ description: "Open in a new tab instead of reusing the active tab." })),
      screenshot: ScreenshotField,
    }),
    async execute(_id, params, signal, onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_open cancelled");
      onUpdate?.({ content: [{ type: "text", text: `Opening ${params.url} in visible Chrome...` }] });
      await pace();
      const browser = getBrowser(ctx);
      const result = await browser.open(String(params.url), Boolean(params.newTab));
      const content: Content = [{ type: "text", text: `Opened tab ${result.index} (tabId ${result.tabId}): ${result.title || "(untitled)"}\n${result.url}` }];
      const details: Record<string, unknown> = { ...result };
      await appendScreenshot(browser, params.screenshot, content, details);
      return { content, details };
    },
  });

  pi.registerTool({
    name: "browser_screenshot",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Screenshot",
    description: "Capture the current visible browser page as a PNG image for visual reasoning. Supports viewport, full-page, or element (selector/ref) screenshots.",
    parameters: Type.Object({
      fullPage: Type.Optional(Type.Boolean({ description: "Capture the full scrollable page instead of just the viewport." })),
      selector: Type.Optional(Type.String({ description: "Optional CSS selector for an element-only screenshot." })),
      ref: Type.Optional(Type.String({ description: "Optional browser_snapshot ref for an element-only screenshot." })),
      nth: Type.Optional(Type.Number({ description: "0-based match index for selector (default: first match)." })),
      attachImage: Type.Optional(Type.Boolean({ description: "Attach image data. Defaults to true; false returns only metadata." })),
    }),
    async execute(_id, params, signal, onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_screenshot cancelled");
      onUpdate?.({ content: [{ type: "text", text: "Capturing browser screenshot..." }] });
      const browser = getBrowser(ctx);
      if (params.ref !== undefined || params.nth !== undefined) await browser.requireFeature("targets-v1");
      const result = await browser.screenshot({ fullPage: params.fullPage, selector: params.selector, ref: params.ref, nth: params.nth, attachImage: params.attachImage });
      const text = [`Screenshot: ${result.title || "(untitled)"}`, result.url, result.width && result.height ? `Viewport: ${result.width}x${result.height}` : undefined].filter(Boolean).join("\n");
      const content: Content = [{ type: "text", text }];
      if (params.attachImage !== false) content.push({ type: "image", data: result.data, mimeType: result.mimeType });
      return { content, details: { ...result, data: params.attachImage === false ? undefined : "[base64 png attached]" } };
    },
  });

  pi.registerTool({
    name: "browser_snapshot",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Snapshot",
    description: "Text accessibility snapshot of the selected tab: roles, names, field values, checked/selected state, and [ref=eN] handles for browser_click/type/upload/screenshot. Cheaper and more reliable than screenshots + coordinates for forms. Refs are valid until the next snapshot of that page; re-snapshot after big changes.",
    parameters: Type.Object({
      selector: Type.Optional(Type.String({ description: "Optional CSS selector to snapshot only part of the page (e.g. form, [role=dialog])." })),
      ref: Type.Optional(Type.String({ description: "Optional ref to snapshot only that subtree." })),
      depth: Type.Optional(Type.Number({ description: "Optional maximum tree depth." })),
      maxChars: Type.Optional(Type.Number({ description: "Maximum characters, 1000-80000. Defaults to 20000." })),
      compact: Type.Optional(Type.Boolean({ description: "Drop unnamed generic wrapper lines. Defaults to true." })),
    }),
    async execute(_id, params, signal, _onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_snapshot cancelled");
      const result = await getBrowser(ctx).snapshot(params);
      const note = result.truncated ? `\n[Truncated at ${result.snapshot.length} of ${result.chars} chars; refs past this point are unavailable. Scope with selector/ref.]` : "";
      return {
        content: [{ type: "text", text: `Snapshot: ${result.title || "(untitled)"}\n${result.url}\n\n${result.snapshot}${note}` }],
        details: { url: result.url, title: result.title, tabId: result.tabId, chars: result.chars, truncated: result.truncated },
      };
    },
  });

  pi.registerTool({
    name: "browser_click",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Click",
    description: "Click the visible browser page by snapshot ref, label, role+name, CSS selector, visible text, or viewport coordinates from the latest screenshot.",
    parameters: Type.Object({
      x: Type.Optional(Type.Number({ description: "Viewport x coordinate in pixels from the latest screenshot." })),
      y: Type.Optional(Type.Number({ description: "Viewport y coordinate in pixels from the latest screenshot." })),
      selector: Type.Optional(Type.String({ description: "CSS selector to click instead of coordinates." })),
      text: Type.Optional(Type.String({ description: "Visible text to click instead of coordinates/selector." })),
      exact: Type.Optional(Type.Boolean({ description: "Require exact text/label/name match." })),
      ...TargetFields,
      button: Type.Optional(StringEnum(MouseButton, { description: "Mouse button. Defaults to left." })),
      clicks: Type.Optional(Type.Number({ description: "Click count, 1-3. Defaults to 1." })),
      screenshot: ScreenshotField,
    }),
    async execute(_id, params, signal, onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_click cancelled");
      const targeted = params.selector || params.text !== undefined || params.ref !== undefined || params.label !== undefined || params.role !== undefined;
      if ((params.x === undefined || params.y === undefined) && !targeted) throw new Error("Provide ref, label, role, selector, text, or x/y.");
      const browser = getBrowser(ctx);
      if (usesNewTargets(params)) await browser.requireFeature("targets-v1");
      onUpdate?.({ content: [{ type: "text", text: "Clicking browser target..." }] });
      await pace();
      const { screenshot, ...action } = params;
      const result = await browser.click(action as any);
      const content: Content = [{ type: "text", text: `Clicked at ${Math.round(result.x)},${Math.round(result.y)}\n${result.title || "(untitled)"}\n${result.url}` }];
      const details: Record<string, unknown> = { ...result };
      await appendScreenshot(browser, screenshot, content, details);
      return { content, details };
    },
  });

  pi.registerTool({
    name: "browser_type",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Type",
    description: "Type text into a field (by ref, label, role+name, CSS selector, or x/y click-to-focus) or into the focused editable element, then verify the field value. Supports clearing the field first. For URL navigation, use browser_open instead of typing into the browser address bar.",
    parameters: Type.Object({
      text: Type.String({ description: "Text to type." }),
      selector: Type.Optional(Type.String({ description: "Optional CSS selector to focus before typing." })),
      ...TargetFields,
      x: Type.Optional(Type.Number({ description: "Optional viewport x of the field to click before typing (with y)." })),
      y: Type.Optional(Type.Number({ description: "Optional viewport y of the field to click before typing (with x)." })),
      exact: Type.Optional(Type.Boolean({ description: "Require exact label/name match." })),
      clear: Type.Optional(Type.Boolean({ description: "Select all and clear current field contents before typing." })),
      speed: Type.Optional(StringEnum(TypeSpeed, { description: "fast: as quickly as possible (with clear:true, plain fields are filled in one step). human: varied keystroke timing with pauses between words and after punctuation, about 10 characters/s, max 1000 characters; use for autocomplete, search-as-you-type or masked fields that miss quick input. Omit for quick, even keystrokes." })),
      delayMs: Type.Optional(Type.Number({ description: "Exact fixed per-character delay in ms (default 20). Do not combine with speed." })),
      screenshot: ScreenshotField,
    }),
    async execute(_id, params, signal, onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_type cancelled");
      if (params.speed !== undefined && params.delayMs !== undefined) throw new Error("Pass either speed or delayMs, not both. No action performed.");
      const browser = getBrowser(ctx);
      if (params.speed !== undefined) await browser.requireFeature("type-speed-v1");
      if (usesNewTargets(params) || params.x !== undefined || params.y !== undefined) await browser.requireFeature("targets-v1");
      onUpdate?.({ content: [{ type: "text", text: `Typing ${String(params.text).length} characters...` }] });
      await pace();
      const { screenshot, ...action } = params;
      const result = await browser.type(action as any);
      const notes = [result.valueFormatted ? "The site reformatted the value (same digits)." : undefined, result.focusMoved ? "Focus moved on after typing (e.g. auto-advancing field)." : undefined].filter(Boolean);
      const content: Content = [{ type: "text", text: `Typed ${result.typedCharacters} characters.${notes.length ? ` ${notes.join(" ")}` : ""}\n${result.title || "(untitled)"}\n${result.url}` }];
      const details: Record<string, unknown> = { ...result };
      await appendScreenshot(browser, screenshot, content, details);
      return { content, details };
    },
  });

  pi.registerTool({
    name: "browser_upload",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Upload",
    description: "Upload one or more explicitly approved local files through the visible browser, using an input[type=file] target or a visible upload control that opens a file chooser.",
    parameters: Type.Object({
      path: Type.Optional(Type.String({ description: "Single local file path to upload. Use an absolute path when possible." })),
      paths: Type.Optional(Type.Array(Type.String({ description: "Local file path to upload." }), { description: "Multiple local file paths to upload." })),
      selector: Type.Optional(Type.String({ description: "CSS selector for input[type=file] or an upload control that opens a file chooser. Defaults to first input[type=file]." })),
      text: Type.Optional(Type.String({ description: "Visible text for an upload control that opens a file chooser, e.g. Upload Resume." })),
      exact: Type.Optional(Type.Boolean({ description: "Require exact text/label/name match." })),
      ...TargetFields,
      timeoutMs: Type.Optional(Type.Number({ description: "Timeout for locating/uploading, default 10000, max 60000." })),
    }),
    async execute(_id, params, signal, onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_upload cancelled");
      const browser = getBrowser(ctx);
      if (usesNewTargets(params)) await browser.requireFeature("targets-v1");
      const count = [params.path, ...(params.paths ?? [])].filter(Boolean).length;
      onUpdate?.({ content: [{ type: "text", text: `Uploading ${count} file${count === 1 ? "" : "s"} through browser...` }] });
      await pace();
      const result = await browser.upload(params as any);
      return {
        content: [{ type: "text", text: `Uploaded ${result.files.length} file${result.files.length === 1 ? "" : "s"} via ${result.method}.\n${result.title || "(untitled)"}\n${result.url}` }],
        details: result,
      };
    },
  });

  pi.registerTool({
    name: "browser_key",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Key",
    description: "Press a keyboard key or shortcut in the active web page, e.g. Enter, Escape, Tab, ArrowDown, Control+A; times repeats it. Meta+T/Control+T and Meta+W/Control+W are emulated as tab open/close actions. For URL navigation, use browser_open instead of address-bar shortcuts.",
    parameters: Type.Object({
      key: Type.String({ description: "Playwright key name or shortcut, e.g. Enter, Escape, Tab, ArrowDown, Control+A." }),
      times: Type.Optional(Type.Number({ description: "Press it this many times, 1-50. Defaults to 1." })),
      screenshot: ScreenshotField,
    }),
    async execute(_id, params, signal, _onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_key cancelled");
      const browser = getBrowser(ctx);
      const times = params.times === undefined ? undefined : Math.max(1, Math.min(Math.floor(Number(params.times)) || 1, 50));
      if (times !== undefined && times > 1) await browser.requireFeature("targets-v1");
      await pace();
      const result = await browser.key(String(params.key), times !== undefined && times > 1 ? times : undefined);
      const content: Content = [{ type: "text", text: `Pressed ${params.key}${result.times ? ` ${result.times} times` : ""}.\n${result.title || "(untitled)"}\n${result.url}` }];
      const details: Record<string, unknown> = { ...result };
      await appendScreenshot(browser, params.screenshot, content, details);
      return { content, details };
    },
  });

  pi.registerTool({
    name: "browser_scroll",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Scroll",
    description: "Scroll the current browser page (or the scrollable panel under x/y) and report the pixels actually moved.",
    parameters: Type.Object({
      direction: Type.Optional(StringEnum(ScrollDirection, { description: "Scroll direction. Defaults to down." })),
      amount: Type.Optional(Type.Number({ description: "Scroll amount in pixels. Defaults to 700; max 3000." })),
      x: Type.Optional(Type.Number({ description: "Optional x coordinate of the panel to scroll." })),
      y: Type.Optional(Type.Number({ description: "Optional y coordinate of the panel to scroll." })),
      screenshot: ScreenshotField,
    }),
    async execute(_id, params, signal, _onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_scroll cancelled");
      await pace();
      const browser = getBrowser(ctx);
      const { screenshot, ...action } = params;
      const result = await browser.scroll(action as any);
      const moved = result.direction === "left" || result.direction === "right" ? result.movedX : result.movedY;
      const actual = moved === undefined ? "" : moved === 0 ? " Nothing moved (already at the edge or not scrollable)." : ` Moved ${Math.abs(moved)}px${result.container === "element" ? " in a scrollable panel" : ""}.`;
      const content: Content = [{ type: "text", text: `Scrolled ${result.direction} ${result.amount}px.${actual}\n${result.title || "(untitled)"}\n${result.url}` }];
      const details: Record<string, unknown> = { ...result };
      await appendScreenshot(browser, screenshot, content, details);
      return { content, details };
    },
  });

  pi.registerTool({
    name: "browser_wait",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Wait",
    description: "Wait for time, visible selector/text, or page load state in the browser. Prefer selector/text over fixed time.",
    parameters: Type.Object({
      ms: Type.Optional(Type.Number({ description: "Milliseconds to wait, max 60000." })),
      selector: Type.Optional(Type.String({ description: "CSS selector that must become visible." })),
      text: Type.Optional(Type.String({ description: "Visible text that must appear." })),
      loadState: Type.Optional(StringEnum(LoadState, { description: "Page load state to wait for." })),
      timeoutMs: Type.Optional(Type.Number({ description: "Timeout for selector/text/load waits. Defaults to 10000; max 60000." })),
      screenshot: ScreenshotField,
    }),
    async execute(_id, params, signal, _onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_wait cancelled");
      const browser = getBrowser(ctx);
      const ms = Math.max(0, Math.min(Number(params.ms) || 0, 60000));
      // Fixed delays run here, not in the bridge: they no longer hold the shared
      // action queue (other Pi sessions) and can be cancelled.
      if (ms > 0) await sleep(ms, signal, "browser_wait");
      const content: Content = [];
      let details: Record<string, unknown> = { waitedMs: ms };
      if (params.selector || params.text || params.loadState) {
        const result = await browser.wait({ selector: params.selector, text: params.text, loadState: params.loadState, timeoutMs: params.timeoutMs });
        content.push({ type: "text", text: `Browser wait complete.\n${result.title || "(untitled)"}\n${result.url}` });
        details = { ...details, ...result };
      } else {
        content.push({ type: "text", text: `Waited ${ms} ms.` });
      }
      await appendScreenshot(browser, params.screenshot, content, details);
      return { content, details };
    },
  });

  pi.registerTool({
    name: "browser_extract",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Extract",
    description: "Extract readable text and optional links from the current browser page or a CSS selector (all matches are joined). Does not include typed field values; use browser_snapshot for forms.",
    parameters: Type.Object({
      selector: Type.Optional(Type.String({ description: "Optional CSS selector whose text should be extracted." })),
      maxText: Type.Optional(Type.Number({ description: "Maximum text characters, 500-50000. Defaults to 12000." })),
      includeLinks: Type.Optional(Type.Boolean({ description: "Include up to 120 page links." })),
    }),
    async execute(_id, params, signal, _onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_extract cancelled");
      const result = await getBrowser(ctx).extract(params as any);
      return { content: [{ type: "text", text: compactJson(result) }], details: result };
    },
  });

  pi.registerTool({
    name: "browser_tabs",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Tabs",
    description: "List all shared automation tabs; switch selects and leases a tab for this Pi session only. Other sessions' leased tabs cannot be controlled or closed. Release hands off control without closing the tab. Prefer stable tabId; index refers to your last returned tab list. Close/release accept tabIds for several tabs at once. Switching retains your other leases; release them when done.",
    parameters: Type.Object({
      action: StringEnum(TabsAction, { description: "Tab action: list, switch, close, or release control without closing." }),
      index: Type.Optional(Type.Number({ description: "Index from this session's last tab list for switch/close/release." })),
      tabId: Type.Optional(Type.Number({ description: "Stable Chrome tab ID for switch/close/release; preferred over index. Release with neither targets this session's selected tab." })),
      tabIds: Type.Optional(Type.Array(Type.Number(), { description: "Several stable tab IDs to close or release in one call." })),
    }),
    async execute(_id, params, signal, _onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_tabs cancelled");
      const browser = getBrowser(ctx);
      if (params.tabIds !== undefined) {
        if (params.action !== "close" && params.action !== "release") throw new Error("tabIds is only supported with close or release.");
        if (params.index !== undefined || params.tabId !== undefined) throw new Error("Use either tabIds or index/tabId, not both.");
        const done: number[] = [];
        const failed: Array<{ tabId: number; error: string }> = [];
        let last: unknown;
        // One tab at a time: each close is its own verified, lease-checked action.
        for (const tabId of [...new Set(params.tabIds.map(Number))]) {
          if (signal?.aborted) break;
          try {
            last = await browser.tabs(params.action as any, undefined, tabId);
            done.push(tabId);
          } catch (error) {
            failed.push({ tabId, error: errorMessage(error) });
          }
        }
        const status = last ?? await browser.tabs("list");
        const summary = { [params.action === "close" ? "closed" : "released"]: done, failed, status };
        return { content: [{ type: "text", text: compactJson(summary) }], details: summary };
      }
      const result = await browser.tabs(params.action as any, params.index, params.tabId);
      return { content: [{ type: "text", text: compactJson(result) }], details: result };
    },
  });

  pi.registerTool({
    name: "browser_close",
    executionMode: BROWSER_EXECUTION_MODE,
    label: "Browser Close",
    description: "Close this Pi session's selected tab (all:false), or release all this session's tab leases without closing tabs (all:true, default). The shared browser bridge stays alive.",
    parameters: Type.Object({ all: Type.Optional(Type.Boolean({ description: "Release this session's tab leases without closing tabs. Defaults to true. false closes only this session's selected tab." })) }),
    async execute(_id, params, signal, _onUpdate, ctx) {
      if (signal?.aborted) throw new Error("browser_close cancelled");
      const browser = getBrowser(ctx);
      await browser.close(params.all !== false);
      const closedAll = params.all !== false;
      return {
        content: [{ type: "text", text: params.all === false ? "Closed this session\'s selected tab." : "Released this session\'s tab leases; shared tabs and bridge remain open." }],
        details: { closedAll, bridgeKeptAlive: closedAll },
      };
    },
  });
}
