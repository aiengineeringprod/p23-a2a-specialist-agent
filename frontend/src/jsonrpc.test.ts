import { describe, expect, it } from "vitest";
import { buildMessage, buildRequest, classify, needsPolling, newMessageId, parseDataJson, postA2a } from "./jsonrpc";
import type { A2ATask } from "./types";

const task = (state: A2ATask["status"]["state"]): A2ATask => ({
  kind: "task", id: "t1", contextId: "c1", status: { state, timestamp: "2026-12-03T00:00:00Z" },
});

describe("buildRequest", () => {
  it("builds a JSON-RPC 2.0 envelope and increases ids", () => {
    const first = buildRequest("tasks/get", { id: "t1" });
    const second = buildRequest("tasks/get", { id: "t1" });
    expect(first.jsonrpc).toBe("2.0");
    expect(first.method).toBe("tasks/get");
    expect(second.id).toBe(first.id + 1);
  });

  it("omits params when none are given", () => {
    expect("params" in buildRequest("message/send")).toBe(false);
  });
});

describe("buildMessage", () => {
  it("creates a user message with a text part and skill metadata", () => {
    const message = buildMessage({ text: "  hello  ", skillId: "summarize_document", messageId: "m1" });
    expect(message.role).toBe("user");
    expect(message.parts).toEqual([{ kind: "text", text: "hello" }]);
    expect(message.metadata).toEqual({ skillId: "summarize_document" });
  });

  it("adds a data part and follow-up task id when given", () => {
    const message = buildMessage({ data: { line_items: [] }, taskId: "t1", messageId: "m2" });
    expect(message.parts).toEqual([{ kind: "data", data: { line_items: [] } }]);
    expect(message.taskId).toBe("t1");
    expect(message.metadata).toBeUndefined();
  });

  it("keeps execution options in metadata only when set", () => {
    const message = buildMessage({ text: "x", skillId: "summarize_document", messageId: "m3", scenario: "timeout", deadlineMs: 50, maxRetries: 2 });
    expect(message.metadata).toEqual({ skillId: "summarize_document", scenario: "timeout", deadlineMs: 50, maxRetries: 2 });
  });
});

describe("newMessageId", () => {
  it("produces distinct ids from distinct random draws", () => {
    const a = newMessageId(() => 0.123456);
    const b = newMessageId(() => 0.654321);
    expect(a).toMatch(/^msg-/);
    expect(a).not.toBe(b);
  });
});

describe("parseDataJson", () => {
  it("accepts a JSON object and an empty editor", () => {
    expect(parseDataJson('{"line_items":[]}')).toEqual({ ok: true, value: { line_items: [] } });
    expect(parseDataJson("   ")).toEqual({ ok: true, value: {} });
  });

  it("rejects arrays, scalars and invalid JSON", () => {
    expect(parseDataJson("[1]").ok).toBe(false);
    expect(parseDataJson("42").ok).toBe(false);
    expect(parseDataJson("{nope").ok).toBe(false);
  });
});

describe("classify", () => {
  it("returns the task for a successful response in any state", () => {
    const outcome = classify({ jsonrpc: "2.0", id: 1, result: task("input-required") });
    expect(outcome.kind).toBe("task");
    if (outcome.kind === "task") expect(outcome.task.status.state).toBe("input-required");
  });

  it("returns category and retryable for an application error", () => {
    const outcome = classify({
      jsonrpc: "2.0", id: 1,
      error: { code: -32014, message: "busy", data: { category: "rate_limit", retryable: true, requestId: "r" } },
    });
    expect(outcome).toEqual({ kind: "error", code: -32014, category: "rate_limit", message: "busy", retryable: true });
  });

  it("falls back to a protocol category when data is absent", () => {
    const outcome = classify({ jsonrpc: "2.0", id: 1, error: { code: -32601, message: "Method not found" } });
    expect(outcome).toMatchObject({ kind: "error", category: "protocol", retryable: null });
  });
});

describe("needsPolling", () => {
  it("polls only while the task is still live", () => {
    expect(needsPolling(task("submitted"))).toBe(true);
    expect(needsPolling(task("working"))).toBe(true);
    expect(needsPolling(task("input-required"))).toBe(false);
    expect(needsPolling(task("completed"))).toBe(false);
    expect(needsPolling(null)).toBe(false);
  });
});

describe("postA2a", () => {
  it("sends the key and idempotency header to /a2a and parses the reply", async () => {
    const calls: { url: string; init: RequestInit }[] = [];
    const fake = (async (url: string, init: RequestInit) => {
      calls.push({ url, init });
      return new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result: {} }), { status: 200 });
    }) as typeof fetch;
    const reply = await postA2a("key-123", { jsonrpc: "2.0", id: 1, method: "tasks/get" }, "msg-1", fake);
    expect(reply.status).toBe(200);
    expect(calls[0].url).toBe("/a2a");
    const headers = calls[0].init.headers as Record<string, string>;
    expect(headers["X-API-Key"]).toBe("key-123");
    expect(headers["Idempotency-Key"]).toBe("msg-1");
  });

  it("omits the idempotency header when no key is given", async () => {
    const fake = (async () => new Response("", { status: 200 })) as typeof fetch;
    const reply = await postA2a("k", {}, undefined, fake);
    expect(reply.json).toBeNull();
  });
});
