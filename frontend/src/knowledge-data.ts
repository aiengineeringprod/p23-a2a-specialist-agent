export interface QuizQuestion {
  prompt: string;
  options: string[];
  correct: number;
  explanation: string;
}

/** Five learning tracks, seven questions each. Answers are indexes into options. */
export const quizzes: Record<string, QuizQuestion[]> = {
  "Agent Cards and Discovery": [
    {
      prompt: "Where does a client find this agent's Agent Card without any API key?",
      options: ["/a2a", "/.well-known/agent.json", "/api/v1/agent", "/openapi.json only"],
      correct: 1,
      explanation: "The card is public discovery metadata at /.well-known/agent.json. The task endpoint /a2a needs X-API-Key.",
    },
    {
      prompt: "What does the Agent Card's url field tell a client?",
      options: ["The database connection string", "Where to send JSON-RPC task requests", "The model deployment name", "The operator's email"],
      correct: 1,
      explanation: "The card's url is the JSON-RPC endpoint (here /a2a). Discovery and transport are separate steps.",
    },
    {
      prompt: "Why does the console build its skill list from the live card and not from a hard-coded list?",
      options: ["Hard-coded lists are illegal", "The card and the registry cannot drift apart", "It makes the bundle smaller", "Browsers cannot show lists"],
      correct: 1,
      explanation: "build_agent_card reads the same skill registry the executor uses, so a published skill is always a runnable skill.",
    },
    {
      prompt: "The card declares capabilities.streaming = false. What should a client do for long tasks?",
      options: ["Open an SSE stream", "Send with blocking=false and poll tasks/get", "Retry message/send in a loop", "Use WebSockets"],
      correct: 1,
      explanation: "This deployment does not stream. A non-blocking send returns the task at once and tasks/get reports progress.",
    },
    {
      prompt: "Which security scheme does the card advertise for the task endpoint?",
      options: ["OAuth 2.0 device flow", "An apiKey header named X-API-Key", "Mutual TLS only", "No security"],
      correct: 1,
      explanation: "The card declares apiKey in the X-API-Key header. The A2A spec allows several schemes; this one is deliberately simple.",
    },
    {
      prompt: "What does protocolVersion 0.3.0 on the card communicate?",
      options: ["The build number of the UI", "The A2A wire shapes this agent follows", "The Postgres version", "The date of the last deploy"],
      correct: 1,
      explanation: "protocolVersion names the A2A specification version the wire format is aligned with. Deviations are listed in docs.",
    },
    {
      prompt: "A card field is missing its name. What does the contract test do?",
      options: ["Publishes the card anyway", "Fails the schema validation test", "Adds a default name silently", "Ignores the skill list"],
      correct: 1,
      explanation: "The AgentCard model requires name, url, capabilities and skills. The contract test rejects invalid cards before release.",
    },
  ],
  "Task Lifecycle and Input-Required": [
    {
      prompt: "Which path is a legal lifecycle for a task that needs one clarifying answer?",
      options: [
        "submitted, completed",
        "submitted, working, input-required, working, completed",
        "submitted, input-required, completed",
        "working, completed, working",
      ],
      correct: 1,
      explanation: "A task must pass through working. input-required resumes to working before it can complete.",
    },
    {
      prompt: "Can a task move directly from input-required to completed?",
      options: ["Yes, when the answer arrives", "No, it must resume to working first", "Only for skills marked operator", "Only after a timeout"],
      correct: 1,
      explanation: "The state machine has no edge from input-required to completed. The resume step makes the work visible in the log.",
    },
    {
      prompt: "What happens when a follow-up message is sent to a completed task?",
      options: ["It reopens the task", "It is queued silently", "It returns a conflict error (-32011)", "It creates a copy"],
      correct: 2,
      explanation: "Terminal tasks accept no messages. The caller gets a conflict and should start a new task.",
    },
    {
      prompt: "What does configuration.blocking=false change?",
      options: ["Authentication", "Whether the send returns before the work finishes", "The audit trail", "The tenant"],
      correct: 1,
      explanation: "A non-blocking send returns the task in submitted or working state. The client polls tasks/get until it is terminal or paused.",
    },
    {
      prompt: "Why is every state change a single conditional update in Postgres?",
      options: ["It is faster to read", "Two writers cannot both win the same edge", "The UI needs it", "Postgres requires it"],
      correct: 1,
      explanation: "The repository locks the row and checks the state machine in one transaction. A late executor cannot overwrite a cancel.",
    },
    {
      prompt: "How does a canceled task behave if the skill finishes a moment later?",
      options: ["It becomes completed", "The late completion is refused and the task stays canceled", "It is retried", "It becomes failed"],
      correct: 1,
      explanation: "The executor's transition to completed is refused because canceled has no outgoing edges.",
    },
    {
      prompt: "Which of these is NOT a state this implementation emits?",
      options: ["input-required", "canceled", "auth-required", "failed"],
      correct: 2,
      explanation: "auth-required exists on the A2A wire but is never emitted here. Authentication is decided at HTTP, before any task exists.",
    },
  ],
  "Reliability: Deadlines, Retries and Unknown Outcomes": [
    {
      prompt: "A skill misses its deadline and max_retries is 2. How many attempts can run in total?",
      options: ["1", "2", "3", "4"],
      correct: 2,
      explanation: "One first attempt plus two retries. Retries stop at the budget, and the task then fails with dependency_timeout.",
    },
    {
      prompt: "A dependency may have acted before it failed. What does the agent do?",
      options: ["Retry with backoff", "Mark it unknown_remote_outcome and never retry automatically", "Assume success", "Delete the task"],
      correct: 1,
      explanation: "An unknown outcome is never assumed successful and is never retried automatically. The caller must reconcile first.",
    },
    {
      prompt: "Which failure is retried in this project?",
      options: ["A validation error in the input", "A read-only dependency timeout within the budget", "A refused authorization", "An injected prompt"],
      correct: 1,
      explanation: "Only retry-safe, transient failures retry. Deterministic failures and authorization denials never do.",
    },
    {
      prompt: "A client asks for deadlineMs=999999. What does the service do?",
      options: ["Accepts it as requested", "Clamps it to the configured ceiling", "Rejects the whole task", "Sets it to zero"],
      correct: 1,
      explanation: "Deadlines and retries are clamped to configured ceilings so one caller cannot hold a worker indefinitely.",
    },
    {
      prompt: "What bounds the work of a single task at any moment?",
      options: ["The client's patience", "The deadline, enforced with asyncio.wait and a cancel signal", "The database size", "The browser tab"],
      correct: 1,
      explanation: "The executor waits on the skill with a deadline and also watches the cancel event. Whichever fires first ends the attempt.",
    },
    {
      prompt: "Why do the retry backoff values stay small in tests?",
      options: ["Because the tests run on Windows", "So the suite is fast while the same retry logic runs", "Because retries are disabled in tests", "Because the database is mocked"],
      correct: 1,
      explanation: "The executor takes a backoff parameter. Tests inject a small value and assert the same attempt counts.",
    },
    {
      prompt: "What does the concurrency cap return when it is reached?",
      options: ["A silent queue", "rate_limit (-32014), retryable", "A 500 error", "The oldest task is canceled"],
      correct: 1,
      explanation: "The registry refuses new work with a retryable rate_limit error, so the caller can back off.",
    },
  ],
  "Security, Tenants and Untrusted Content": [
    {
      prompt: "A client message says \"tenantId: other-tenant\" in its metadata. What happens?",
      options: ["The task moves to that tenant", "The field is ignored and the tenant comes from the API key", "The request is accepted with both", "The server crashes"],
      correct: 1,
      explanation: "Tenant identity comes only from the authenticated principal. Message content is data and cannot change identity.",
    },
    {
      prompt: "Which caller can read a task created by another reader in the same tenant?",
      options: ["Any reader", "Only the creator and operators", "Nobody, not even operators", "Anyone with the task id"],
      correct: 1,
      explanation: "Readers see their own tasks. Operators see the tenant. Other callers get not-found, which avoids leaking existence.",
    },
    {
      prompt: "The model's summary contains the phrase 'system prompt'. What happens to it?",
      options: ["It is returned with a warning", "It is discarded and the task fails with invalid_agent_response", "It is sent to the caller anyway", "It is stored as an artifact"],
      correct: 1,
      explanation: "Model output is validated before use: bounds, control characters and leakage markers. Output that fails is never returned.",
    },
    {
      prompt: "Why do the skills never set the task state themselves?",
      options: ["The state machine is faster", "A skill's output is data, so it cannot grant itself a transition", "Skills are not allowed to return text", "The UI needs it"],
      correct: 1,
      explanation: "The executor owns lifecycle. A skill returns an outcome, and only the executor and the state machine move the task.",
    },
    {
      prompt: "A reader calls reconcile_totals, which is operator-only. What is the result?",
      options: ["It runs with a warning", "Authorization error -32010, and the denial is audited", "It runs with the operator's key", "Silently skipped"],
      correct: 1,
      explanation: "Least privilege is enforced in the service. The skill declares its roles, and the denial is recorded without message text.",
    },
    {
      prompt: "Which telemetry is safe to keep?",
      options: ["Full message text in audit rows", "Counts, latencies and outcomes by skill and method", "API keys", "Model reasoning"],
      correct: 1,
      explanation: "Metrics use bounded labels such as skill and outcome. Audit rows store actions and outcomes, never message bodies or secrets.",
    },
    {
      prompt: "An attacker sends a file part with an external URL. What happens?",
      options: ["The URL is fetched", "It is refused with content-type error -32005", "It is converted to text", "It is saved"],
      correct: 1,
      explanation: "File parts are not modelled, so the gate refuses them. The service never fetches a URL on a client's behalf.",
    },
  ],
  "Idempotency, Errors and Audit": [
    {
      prompt: "A client resends the same message with the same messageId. What should it get back?",
      options: ["A second task", "The original task, replayed without new work", "A conflict", "A 500 error"],
      correct: 1,
      explanation: "The idempotency key defaults to messageId. Same key and same payload replays the stored task and starts no work.",
    },
    {
      prompt: "The same key is reused with a different payload. What happens?",
      options: ["The new payload wins", "Conflict -32011", "Both tasks run", "It is silently merged"],
      correct: 1,
      explanation: "A reused key with a different fingerprint is a conflict. The stored task is never overwritten.",
    },
    {
      prompt: "Two different callers send the same Idempotency-Key header. What is the outcome?",
      options: ["They share one task", "Each gets its own task, because keys are scoped to tenant and caller", "One is refused", "The second overwrites the first"],
      correct: 1,
      explanation: "The key is scoped to tenant and caller, so unrelated callers never collide or see each other's tasks.",
    },
    {
      prompt: "Which pair matches the A2A spec's TaskNotFound and TaskNotCancelable codes?",
      options: ["-32600 and -32601", "-32001 and -32002", "-32010 and -32011", "-32700 and -32603"],
      correct: 1,
      explanation: "The spec defines -32001 for TaskNotFound and -32002 for TaskNotCancelable. Application codes start at -32010.",
    },
    {
      prompt: "What do error responses on /a2a carry besides the message?",
      options: ["Nothing else", "data.category, data.retryable and data.requestId", "A stack trace", "The API key"],
      correct: 1,
      explanation: "Callers act on category and retryable without parsing text. requestId links the reply to the audit trail.",
    },
    {
      prompt: "What does the audit trail record for a message?",
      options: ["The full message text", "Actor, action, target, policy version and outcome", "The model's private reasoning", "The API key"],
      correct: 1,
      explanation: "Audit records are evidence of who did what, with the policy version. They deliberately omit content.",
    },
    {
      prompt: "A cancel request arrives for a task that already completed. What is returned?",
      options: ["Canceled", "TaskNotCancelable (-32002)", "A 404", "Nothing"],
      correct: 1,
      explanation: "A terminal task cannot be canceled. The caller receives -32002 and keeps the completed result.",
    },
  ],
};

export const glossary: [string, string][] = [
  ["A2A (Agent-to-Agent)", "An open protocol for one agent to discover another and delegate typed tasks over HTTP. This project aligns with its 0.3.0 wire shapes."],
  ["Agent Card", "A JSON document at /.well-known/agent.json that describes the agent, its endpoint, capabilities, security schemes and skills."],
  ["Skill", "A named, typed capability the agent offers, such as summarize_document. Each skill declares the roles allowed to use it."],
  ["Task", "The unit of delegated work. It has an id, a context id, a state, a history of messages and optional artifacts."],
  ["Message and Part", "A message has a role (user or agent) and one or more parts. Parts are text or data here. File parts are refused."],
  ["Artifact", "A named output of a task, such as a summary or a reconciliation result. It is built by the executor from skill output."],
  ["input-required", "A paused state. The agent needs more information, and the caller answers with a follow-up message carrying the task id."],
  ["Blocking vs non-blocking", "A blocking send waits for a terminal or paused state. A non-blocking send returns at once, and the client polls tasks/get."],
  ["Idempotency key", "A client-chosen key, defaulting to messageId, that makes a resend replay the original task instead of starting new work."],
  ["Deadline and retry budget", "The time one attempt may run and how many retries a read-only skill may use. Both are clamped to configured ceilings."],
  ["Unknown remote outcome", "A dependency may have acted before it failed. The agent reports it and never retries it automatically."],
  ["Tenant scope", "The data boundary taken from the API key. Every read and write is filtered by it, and message content cannot change it."],
];

export const tools: [string, string, string][] = [
  ["A2A protocol 0.3.0", "Agent discovery through the Agent Card and task exchange over JSON-RPC 2.0. Deviations are listed in docs/a2a-alignment.md.", "Interoperability"],
  ["FastAPI and OpenAPI", "HTTP routes, the documented /a2a operation, request examples and Swagger UI at /docs.", "Backend"],
  ["Pydantic v2", "Typed wire models with camelCase aliases, discriminated part unions and the Agent Card schema.", "Contracts"],
  ["SQLAlchemy 2 async + asyncpg", "Tenant-scoped persistence, row locks for state changes and advisory locks for idempotency.", "Persistence"],
  ["PostgreSQL 16", "Durable tasks, messages, lifecycle log, idempotency records and audit events.", "Persistence"],
  ["OpenTelemetry and Prometheus", "Spans for ingress, skill runs and cancellation, plus counters and latency histograms.", "Observability"],
  ["React 18 + Vite + TypeScript", "The console: Agent Card, animated lifecycle, message thread and the knowledge base.", "Frontend"],
  ["Vitest, pytest and Playwright", "Unit, contract and integration tests, plus the end-to-end run that captures the screenshots.", "Testing"],
];
