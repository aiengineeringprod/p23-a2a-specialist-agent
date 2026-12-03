# A2A alignment and deviations

This project implements an A2A-style specialist. It follows the A2A protocol 0.3.0 wire shapes where
they are practical for a single-process learning slice, and it says plainly where it differs.

## Aligned
| Area | What this project does |
|---|---|
| Discovery | `GET /.well-known/agent.json` returns an Agent Card (also at `/.well-known/agent-card.json`). Public, no key. |
| Card fields | `protocolVersion`, `name`, `description`, `url`, `preferredTransport: JSONRPC`, `version`, `capabilities`, `securitySchemes`, `security`, `defaultInputModes`, `defaultOutputModes`, `skills`. camelCase on the wire. |
| Skills | Each skill has `id`, `name`, `description`, `tags`, `examples`, `inputModes`, `outputModes`. |
| Transport | JSON-RPC 2.0 request and response envelopes. Batch requests are refused. |
| Methods | `message/send`, `tasks/get`, `tasks/cancel`. |
| Messages | `kind: "message"`, `messageId`, `role` (`user`/`agent`), `parts`, `taskId`, `contextId`. |
| Parts | `kind: "text"` and `kind: "data"`. File parts are refused with `-32005` (ContentTypeNotSupported). |
| Tasks | `kind: "task"`, `id`, `contextId`, `status {state, message, timestamp}`, `history`, `artifacts`, `metadata`. |
| States | Nine A2A names exist in the wire model. Six are emitted: submitted, working, input-required, completed, canceled, failed. |
| Blocking | `configuration.blocking` (default true). `false` returns early; the client polls `tasks/get`. |
| Error codes | -32001 TaskNotFound, -32002 TaskNotCancelable, -32005 ContentTypeNotSupported, -32006 InvalidAgentResponse, plus the JSON-RPC standard -32600, -32601, -32602, -32603. |

## Deviations
| Deviation | Reason |
|---|---|
| Card url and task endpoint are `/a2a`, a single path. | Simple routing for a learning slice. The card's `url` field carries the real endpoint. |
| Card is served at both `agent.json` (PRD) and `agent-card.json` (later A2A naming). | Both names are in use; the PRD asks for the first. |
| Security scheme is `apiKey` in `X-API-Key`. No OAuth, no mTLS. | The PRD mandates X-API-Key. A2A permits this scheme. |
| `Idempotency-Key` header, defaulting to `message.messageId`. | A2A has no standard idempotency key. messageId is already client-unique. |
| Execution options in `message.metadata`: `skillId`, `deadlineMs`, `maxRetries`, `scenario`. | A2A has no deadline or retry fields. Values are clamped to configured ceilings. |
| Application error codes -32010 to -32015, with `data.category`, `data.retryable`, `data.requestId`. | The PRD requires distinct categories (authorization, conflict, timeouts, rate limits, unknown outcome). The spec leaves custom codes to implementations. |
| No `message/stream` and no push notifications. The card says `streaming: false`, `pushNotifications: false`. | Scope. Polling covers the progress use case. |
| Errors for REST routes use `{error:{code,message}, request_id}`. | Standard in this series of projects. |
| `failed` tasks carry the error in `metadata.error` and in the agent status message, not as a JSON-RPC error. | The task was accepted; its work failed. This matches the A2A model of task state. |
| `rejected`, `auth-required` and `unknown` are never emitted. | Authentication is decided at HTTP before any task exists. |
