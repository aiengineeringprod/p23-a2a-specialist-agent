import type { A2AMessage, A2ATask, JsonRpcResponse, Part } from "./types";

let nextId = 1;

/** Build a JSON-RPC 2.0 request. Ids increase for each call in this browser session. */
export function buildRequest(method: string, params?: Record<string, unknown>, id?: number) {
  const body: { jsonrpc: "2.0"; id: number; method: string; params?: Record<string, unknown> } = {
    jsonrpc: "2.0",
    id: id ?? nextId++,
    method,
  };
  if (params !== undefined) body.params = params;
  return body;
}

/** A client message id. Used as the default idempotency key, so a resend never starts a second task. */
export function newMessageId(random: () => number = Math.random): string {
  return `msg-${Date.now().toString(36)}-${random().toString(36).slice(2, 10)}`;
}

export interface MessageInput {
  text?: string;
  data?: Record<string, unknown>;
  skillId?: string;
  taskId?: string;
  messageId: string;
  scenario?: string;
  deadlineMs?: number;
  maxRetries?: number;
}

/** Build a user message. Metadata carries the skill and optional execution options. */
export function buildMessage(input: MessageInput): A2AMessage {
  const parts: Part[] = [];
  if (input.text?.trim()) parts.push({ kind: "text", text: input.text.trim() });
  if (input.data) parts.push({ kind: "data", data: input.data });
  const metadata: Record<string, unknown> = {};
  if (input.skillId) metadata.skillId = input.skillId;
  if (input.scenario) metadata.scenario = input.scenario;
  if (input.deadlineMs !== undefined) metadata.deadlineMs = input.deadlineMs;
  if (input.maxRetries !== undefined) metadata.maxRetries = input.maxRetries;
  const message: A2AMessage = { kind: "message", messageId: input.messageId, role: "user", parts };
  if (input.taskId) message.taskId = input.taskId;
  if (Object.keys(metadata).length > 0) message.metadata = metadata;
  return message;
}

export type ParsedData = { ok: true; value: Record<string, unknown> } | { ok: false; error: string };

/** The data-part editor accepts only a JSON object. */
export function parseDataJson(text: string): ParsedData {
  if (!text.trim()) return { ok: true, value: {} };
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return { ok: false, error: "Data must be valid JSON" };
  }
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    return { ok: false, error: "Data must be a JSON object" };
  }
  return { ok: true, value: value as Record<string, unknown> };
}

export type Outcome =
  | { kind: "task"; task: A2ATask }
  | { kind: "error"; code: number; category: string; message: string; retryable: boolean | null };

/** Classify a JSON-RPC response: a task (any state) or a protocol/application error. */
export function classify(response: JsonRpcResponse): Outcome {
  if (response.error) {
    return {
      kind: "error",
      code: response.error.code,
      category: response.error.data?.category ?? "protocol",
      message: response.error.message,
      retryable: typeof response.error.data?.retryable === "boolean" ? response.error.data.retryable : null,
    };
  }
  return { kind: "task", task: response.result as A2ATask };
}

/** Terminal and paused states need no more polling; live states do. */
export function needsPolling(task: A2ATask | null): boolean {
  return task !== null && (task.status.state === "submitted" || task.status.state === "working");
}

/** POST one JSON-RPC message to the A2A endpoint with the in-memory API key. */
export async function postA2a(
  apiKey: string,
  body: unknown,
  idempotencyKey?: string,
  fetchImpl: typeof fetch = fetch,
) {
  const started = performance.now();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "application/json",
    "X-API-Key": apiKey,
  };
  if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;
  const response = await fetchImpl("/a2a", { method: "POST", headers, body: JSON.stringify(body) });
  const text = await response.text();
  const json = text ? (JSON.parse(text) as unknown) : null;
  return { status: response.status, json, milliseconds: Math.round(performance.now() - started) };
}
