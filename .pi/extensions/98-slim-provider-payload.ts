import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

// Slims text that Pi itself generates: built-in tool descriptions/schemas and a
// few built-in prompt lines. JARVIS-owned tools and rules are written tersely at
// their source and pass through untouched, so every provider sees the same text.
// pi-anthropic-oauth never fires before_provider_request, so Claude only gets
// the prompt-section half (see docs/SYSTEM_PROMPT_TOKEN_AUDIT.md).

function toolName(tool: any): string | undefined {
  return typeof tool?.name === "string" ? tool.name : typeof tool?.function?.name === "string" ? tool.function.name : undefined;
}

// Exact, semantics-preserving substitutions only. Never replace a whole rules
// block: it may contain new upstream guidance or project-specific safety gates.
// Every key must be a line the installed Pi emits; a test checks this so entries
// that upstream has reworded are noticed and pruned.
export const PROMPT_LINE_COMPACTIONS: Record<string, string> = {
  "- bash: Execute bash commands (ls, grep, find, etc.)": "- bash: Execute shell commands.",
  "- edit: Make precise file edits with exact text replacement, including multiple disjoint edits in one call": "- edit: Exact text replacements; batch disjoint edits.",
  "- write: Create or overwrite files": "- write: Create/overwrite files.",
  "- Use read to examine files instead of cat or sed.": "- Examine files with read, not cat/sed.",
  "- You can inspect PI_* environment variables for current model and session details.": "- Inspect PI_* env vars for current model/session details.",
  "- Use codemode to batch independent tool calls (Promise.allSettled), chain them, or filter large output, instead of many separate calls.": "- Use codemode to batch independent calls (Promise.allSettled), chain calls, or filter large output; avoid many separate calls.",
  "- Be concise in your responses": "- Be concise.",
  "- Show file paths clearly when working with files": "- Show file paths clearly.",
};

function compactPromptLines(text: string): string {
  return text.split("\n").map((line) => PROMPT_LINE_COMPACTIONS[line] ?? line).join("\n");
}

function compactInstructions(instructions: string): string {
  let text = instructions.replace(
    /(<(?:tools|rules)>\n)([\s\S]*?)(\n<\/(?:tools|rules)>)/g,
    (_match, start, body, end) => start + compactPromptLines(body) + end,
  );

  text = text.replace(
    /Pi documentation \(read only[^\n]*\):\n- Main documentation: ([^\n]+)\n- Additional docs: ([^\n]+)\n- Examples: ([^\n]+)\n(?:- (?:When reading|When asked|When working|Always read)[^\n]*\n?)+/,
    "Pi docs only when relevant: README $1; docs $2; examples $3. Read relevant docs first.",
  );

  return text;
}

// Built-in tools only. Their nested parameter prose is stripped as well.
const BUILTIN_TOOL_DESCRIPTIONS: Record<string, string> = {
  read: "Read a file/image; use offset/limit for large text.",
  bash: "Run a bash command in cwd; optional timeout.",
  edit: "Edit one file by exact unique text replacements.",
  write: "Write/overwrite a file, creating parent dirs.",
  grep: "Search file contents; supports path/glob/context/limit.",
};

const SCHEMA_MAP_KEYS = new Set(["properties", "patternProperties", "$defs", "definitions", "dependentSchemas", "dependencies"]);
const SCHEMA_CHILD_KEYS = new Set([
  "items", "prefixItems", "additionalItems", "additionalProperties", "unevaluatedItems", "unevaluatedProperties",
  "contains", "propertyNames", "not", "if", "then", "else", "allOf", "anyOf", "oneOf",
]);

function stripNestedSchemaMetadata(value: any): any {
  if (Array.isArray(value)) return value.map(stripNestedSchemaMetadata);
  if (!value || typeof value !== "object") return value;

  const copy: any = {};
  for (const [key, child] of Object.entries(value)) {
    // Strip schema annotations, never property names or literal values in
    // defaults/const/enum. A parameter named "description" is still a parameter.
    if (key === "description" || key === "title" || key === "$comment" || key === "examples") continue;
    if (SCHEMA_MAP_KEYS.has(key) && child && typeof child === "object" && !Array.isArray(child)) {
      copy[key] = Object.fromEntries(Object.entries(child).map(([name, schema]) => [name, stripNestedSchemaMetadata(schema)]));
    } else {
      copy[key] = SCHEMA_CHILD_KEYS.has(key) ? stripNestedSchemaMetadata(child) : child;
    }
  }
  return copy;
}

function compactDescription(description: string, override: string): string {
  // Pi appends script-call/return-type guidance after preparing the loadout.
  // Retain it: codemode intentionally does not duplicate direct tool declarations.
  const marker = description.lastIndexOf("\n\nCodemode: ");
  return override + (marker >= 0 ? description.slice(marker) : "");
}

function compactTool(tool: any): any {
  if (!tool || typeof tool !== "object") return tool;
  const override = BUILTIN_TOOL_DESCRIPTIONS[toolName(tool) ?? ""];
  if (!override) return tool;

  const copy: any = { ...tool };
  if (typeof copy.description === "string") copy.description = compactDescription(copy.description, override);
  if (copy.parameters) copy.parameters = stripNestedSchemaMetadata(copy.parameters);
  if (copy.input_schema) copy.input_schema = stripNestedSchemaMetadata(copy.input_schema);
  if (copy.function && typeof copy.function === "object") {
    copy.function = { ...copy.function };
    if (typeof copy.function.description === "string") copy.function.description = compactDescription(copy.function.description, override);
    if (copy.function.parameters) copy.function.parameters = stripNestedSchemaMetadata(copy.function.parameters);
  }
  return copy;
}

function compactDeferredToolOutputs(input: any): any {
  if (!Array.isArray(input)) return input;
  return input.map((item) => {
    if (!item || (item.type !== "tool_search_output" && item.type !== "additional_tools") || !Array.isArray(item.tools)) return item;
    return { ...item, tools: item.tools.map(compactTool) };
  });
}

export default function slimProviderPayload(pi: ExtensionAPI) {
  pi.on("before_agent_start", (event) => {
    const options = event.systemPromptOptions;
    // Returning a systemPrompt would force the whole prefix and move later tool
    // additions into it (see docs/PROMPT_CACHE.md). Mutate only generated
    // sections; Pi then persists append-only prompt deltas. Custom/forced prompts
    // and other extensions' explicit sections remain owned by their authors.
    if (!options?.sections || options.customPrompt || options.forceSystemPrompt !== undefined) return;
    for (const name of ["tools", "rules", "docs"]) {
      if (Object.prototype.hasOwnProperty.call(options.sections, name)) continue;
      const match = event.systemPrompt.match(new RegExp(`(?:^|\\n)<${name}>\\n([\\s\\S]*?)\\n</${name}>(?=\\n|$)`));
      if (!match) continue;
      const original = match[1];
      const compacted = name === "docs" ? compactInstructions(original) : compactPromptLines(original);
      if (compacted !== original) options.sections[name] = compacted;
    }
  });

  pi.on("before_provider_request", (event) => {
    const payload: any = event.payload;
    return {
      ...payload,
      instructions: typeof payload.instructions === "string" ? compactInstructions(payload.instructions) : payload.instructions,
      input: compactDeferredToolOutputs(payload.input),
      tools: Array.isArray(payload.tools) ? payload.tools.map(compactTool) : payload.tools,
    };
  });
}
