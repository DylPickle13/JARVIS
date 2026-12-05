import type { ProviderModelConfig } from "@earendil-works/pi-coding-agent";

export type ChatModel = Extract<ProviderModelConfig, { maxTokens: number }>;
export type ProviderSeed = {
	provider: string;
	baseUrlEnvKeys: string[];
	apiKeyEnvKeys: string[];
	adminSessionEnvKeys: string[];
	defaultBaseUrl: string;
	models: ChatModel[];
};

export const OMLX_COMPAT: ChatModel["compat"] = {
	supportsDeveloperRole: false,
	supportsReasoningEffort: false,
	maxTokensField: "max_tokens",
};
export const LOCAL_ZERO_COST = { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 } as const;
const qwen = (id: string, contextWindow: number): ChatModel => ({
	id, name: id, reasoning: true, input: ["text", "image"],
	contextWindow, maxTokens: 32768, cost: LOCAL_ZERO_COST,
	compat: { thinkingFormat: "qwen-chat-template" },
});
// Qwen3.8 template accepts only xhigh/medium/low. Pi levels pass through
// unchanged (no remapping); unsupported levels are hidden, not translated.
const qwen38 = (id: string): ChatModel => ({
	...qwen(id, 262144),
	thinkingLevelMap: { minimal: null, low: "low", medium: "medium", high: null, xhigh: "xhigh", max: null },
	compat: {
		thinkingFormat: "chat-template",
		chatTemplateKwargs: {
			enable_thinking: { $var: "thinking.enabled" },
			preserve_thinking: true,
			reasoning_effort: { $var: "thinking.effort", omitWhenOff: true },
		},
	},
});
// Qwen4 template accepts only xhigh/high/low/off. Pi levels pass through
// unchanged (no remapping); unsupported levels are hidden, not translated.
const qwen4 = (id: string): ChatModel => ({
	...qwen38(id),
	contextWindow: 524288, // offline fallback; live oMLX max_context_window wins
	thinkingLevelMap: { minimal: null, low: "low", medium: null, high: "high", xhigh: "xhigh", max: null },
});

// Verified request-shaping overrides; limits are offline/first-run fallbacks.
export const OMLX_PROVIDER_SEEDS: ProviderSeed[] = [
	{
		provider: "omlx",
		baseUrlEnvKeys: ["OMLX_BASE_URL", "JARVIS_VOICE_BASE_URL"],
		apiKeyEnvKeys: ["OMLX_API_KEY", "JARVIS_VOICE_API_KEY"],
		adminSessionEnvKeys: ["OMLX_ADMIN_SESSION"],
		defaultBaseUrl: "http://127.0.0.1:8000/v1",
		models: [qwen("Qwen3.5-9B-4bit", 24576)],
	},
	{
		provider: "omlx-64",
		baseUrlEnvKeys: ["OMLX_64_BASE_URL"],
		apiKeyEnvKeys: ["OMLX_64_API_KEY", "OMLX_API_KEY", "JARVIS_VOICE_API_KEY"],
		adminSessionEnvKeys: ["OMLX_64_ADMIN_SESSION"],
		defaultBaseUrl: "http://127.0.0.1:8000/v1",
		models: [qwen38("Qwen3.8-27B-4bit"), qwen38("Qwen3.8-27B-Uncensored-MLX-4bit"), qwen4("Qwen4-35B-A3B-oQ6e-mtp")],
	},
];
