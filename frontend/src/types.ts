export type Role = "reader" | "operator";

export interface Session {
  tenant_id: string;
  caller_id: string;
  role: Role;
}

export type TaskState = "submitted" | "working" | "input-required" | "completed" | "canceled" | "failed";

export interface TextPart {
  kind: "text";
  text: string;
}

export interface DataPart {
  kind: "data";
  data: Record<string, unknown>;
}

export type Part = TextPart | DataPart;

export interface A2AMessage {
  kind: "message";
  messageId: string;
  role: "user" | "agent";
  parts: Part[];
  taskId?: string;
  contextId?: string;
  metadata?: Record<string, unknown>;
}

export interface Transition {
  from: string | null;
  to: string;
  reason: string;
  at: string;
}

export interface Artifact {
  artifactId: string;
  name: string;
  parts: Part[];
}

export interface TaskError {
  category: string;
  message: string;
  retryable: boolean;
}

export interface A2ATask {
  kind: "task";
  id: string;
  contextId: string;
  status: { state: TaskState; message?: A2AMessage; timestamp: string };
  history?: A2AMessage[];
  artifacts?: Artifact[];
  metadata?: {
    skillId?: string;
    callerId?: string;
    stateTransitions?: Transition[];
    attempts?: number;
    error?: TaskError;
  };
}

export interface AgentSkill {
  id: string;
  name: string;
  description: string;
  tags: string[];
  examples: string[];
  inputModes: string[];
  outputModes: string[];
}

export interface AgentCard {
  protocolVersion: string;
  name: string;
  description: string;
  url: string;
  preferredTransport: string;
  version: string;
  provider?: { organization: string; url: string };
  capabilities: { streaming: boolean; pushNotifications: boolean; stateTransitionHistory: boolean };
  securitySchemes?: Record<string, Record<string, string>>;
  security?: Record<string, string[]>[];
  defaultInputModes: string[];
  defaultOutputModes: string[];
  skills: AgentSkill[];
}

export interface JsonRpcResponse {
  jsonrpc: "2.0";
  id: number | string | null;
  result?: unknown;
  error?: { code: number; message: string; data?: { category?: string; retryable?: boolean; requestId?: string } };
}

export interface Exchange {
  id: number;
  method: string;
  httpStatus: number;
  milliseconds: number;
  request: unknown;
  response: unknown;
  at: string;
}

export interface TaskSummary {
  task_id: string;
  context_id: string;
  skill_id: string;
  state: TaskState;
  caller_id: string;
  updated_at: string;
}

export interface AuditEvent {
  id: number;
  caller_id: string;
  request_id: string;
  action: string;
  target: string;
  outcome: string;
  policy_version: string;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface ApiError {
  error: { code: string; message: string };
  request_id: string;
}
