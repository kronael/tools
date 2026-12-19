import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { register } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

// The extension imports pi's packages, which are peer dependencies; stub them.
const stub = "export class Text {}";
register(
	`data:text/javascript,${encodeURIComponent(`
export async function resolve(spec, ctx, next) {
	if (spec.startsWith("@earendil-works/")) return { url: "data:text/javascript,${encodeURIComponent(stub)}", shortCircuit: true };
	return next(spec, ctx);
}`)}`,
);

test("a compaction runs SessionStart hooks matching compact and queues their context", async () => {
	const home = mkdtempSync(join(tmpdir(), "pi-hooks-"));
	mkdirSync(join(home, ".claude"));
	const hook = (matcher: string, text: string) => ({ matcher, hooks: [{ type: "command", command: `echo ${text}` }] });
	writeFileSync(
		join(home, ".claude", "settings.json"),
		JSON.stringify({ hooks: { SessionStart: [hook("compact", "RECOVER"), hook("startup", "STARTUP")] } }),
	);
	process.env.HOME = home;

	const handlers = new Map<string, (event: unknown, ctx: unknown) => Promise<any>>();
	const pi = {
		on: (name: string, fn: (event: unknown, ctx: unknown) => Promise<any>) => handlers.set(name, fn),
		registerCommand: () => {},
		registerEntryRenderer: () => {},
		appendEntry: () => {},
	};
	const ctx = {
		cwd: home,
		hasUI: false,
		model: { id: "m", provider: "p" },
		sessionManager: { getSessionId: () => "s", getSessionFile: () => undefined, getEntries: () => [] },
	};
	const { default: claudeHooks } = await import("../extensions/claude-hooks.ts");
	claudeHooks(pi as never);

	await handlers.get("session_start")!({ reason: "startup" }, ctx);
	await handlers.get("before_agent_start")!({}, ctx);
	await handlers.get("session_compact")!({ reason: "manual" }, ctx);
	const next = await handlers.get("before_agent_start")!({}, ctx);
	assert.equal(next.message.content, "RECOVER");
});
