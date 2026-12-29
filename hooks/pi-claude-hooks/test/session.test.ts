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

test("a Stop hook gets pi's session id in its payload and in CLAUDE_CODE_SESSION_ID", async () => {
	const home = mkdtempSync(join(tmpdir(), "pi-hooks-"));
	mkdirSync(join(home, ".claude"));
	const echo =
		"python3 -c 'import json, os, sys; payload = json.load(sys.stdin); " +
		'print(json.dumps({"decision": "block", "reason": payload["session_id"] + " " + os.environ["CLAUDE_CODE_SESSION_ID"]}))\'';
	writeFileSync(
		join(home, ".claude", "settings.json"),
		JSON.stringify({ hooks: { Stop: [{ hooks: [{ type: "command", command: echo }] }] } }),
	);
	process.env.HOME = home;

	const handlers = new Map<string, (event: unknown, ctx: unknown) => Promise<any>>();
	const pi = {
		on: (name: string, fn: (event: unknown, ctx: unknown) => Promise<any>) => handlers.set(name, fn),
		registerCommand: () => {},
		registerEntryRenderer: () => {},
		appendEntry: () => {},
	};
	let session = "pi-1";
	const ctx = {
		cwd: home,
		hasUI: false,
		model: { id: "m", provider: "p" },
		sessionManager: { getSessionId: () => session, getSessionFile: () => undefined, getEntries: () => [] },
	};
	const { default: claudeHooks } = await import("../extensions/claude-hooks.ts");
	claudeHooks(pi as never);

	const stop = async () => {
		await handlers.get("session_start")!({ reason: "startup" }, ctx);
		const settled = await handlers.get("agent_before_settle")!(
			{ outcome: "completed", entries: [], context: { contextMessages: [] } },
			ctx,
		);
		return settled.entries[0].content;
	};
	assert.equal(await stop(), "pi-1 pi-1");
	session = "pi-2";
	assert.equal(await stop(), "pi-2 pi-2");
});
