import { BookOpen, CheckCircle2, Code2, Layers, ShieldCheck } from "lucide-react";
import Lifecycle from "./LifecycleFigure";
import { glossary, tools } from "./knowledge-data";

export const sourceModules = [
  "a2a_wire", "a2a_errors", "a2a_agent_card", "a2a_jsonrpc", "state_machine", "messages", "idempotency",
  "executor", "running", "service", "repository", "policy", "providers", "skill_base", "skill_summarize",
  "skill_action_items", "skill_reconcile", "main",
] as const;

const moduleCaptions: Record<string, string> = {
  a2a_wire: "Wire models in A2A shapes: Message, Part, Task, Artifact and the Agent Card, camelCase on the wire.",
  a2a_errors: "A2A JSON-RPC error codes. Spec codes sit at -32001 to -32006; application codes carry category and retryable.",
  a2a_agent_card: "Builds the published card from the live skill registry, so the card cannot drift from what runs.",
  a2a_jsonrpc: "The single /a2a endpoint: parses JSON-RPC, dispatches message/send, tasks/get and tasks/cancel, and shapes errors.",
  state_machine: "The only legal lifecycle edges. Terminal states have no exits, so a canceled task can never complete.",
  messages: "Inbound gate for untrusted content: refuses file parts, bounds sizes, strips control characters, never echoes input.",
  idempotency: "A fingerprint of the payload. The same key with the same payload replays; a different payload conflicts.",
  executor: "Runs one skill under a deadline, with bounded retries, cancellation and unknown-outcome handling.",
  running: "The concurrency cap and the per-task cancel signal for work in this process.",
  service: "Ingress orchestration: policy, idempotency, state changes, the executor hand-off and audit events.",
  repository: "Tenant-scoped Postgres writes. Each state change locks the row and checks the state machine in one transaction.",
  policy: "Deny-by-default role and ownership rules. Tenant scope itself comes from the authenticated key.",
  providers: "The model adapter: a deterministic fixture by default, and an Azure OpenAI path that is not verified live.",
  skill_base: "The skill contract. A skill returns an outcome; it never sets task state itself.",
  skill_summarize: "A read-only skill. Model output is validated for length, control characters and leakage before use.",
  skill_action_items: "A deterministic extractor that returns a structured data part.",
  skill_reconcile: "An operator-only skill that pauses in input-required until the caller answers with an expected total.",
  main: "FastAPI routes, the published Agent Card, the documented /a2a operation, the auth dependency and error envelopes.",
};

export function LifecycleLesson() {
  return <Lifecycle state="input-required" visited={["submitted", "working", "input-required"]} />;
}

export function AgentFlow() {
  const steps = ["Discover", "Send task", "Pause for input", "Resume", "Deliver"];
  return <figure className="card flow-figure" aria-label="A2A conversation in five steps">
    <svg viewBox="0 0 820 150" role="img" aria-labelledby="a2a-flow-title">
      <title id="a2a-flow-title">Discover the card, send a task, pause for input, resume on the same task, then deliver an artifact</title>
      <path className="flow-track" d="M70 70 H750" />
      <path className="flow-pulse" d="M70 70 H750" />
      {steps.map((label, index) => {
        const x = 70 + index * 170;
        return <g key={label}>
          <rect x={x - 66} y={46} width={132} height={48} rx={10} className={index === 2 ? "node-back" : "node-step"} />
          <text x={x} y={75} textAnchor="middle" className="svg-label small">{label}</text>
        </g>;
      })}
      <text x={410} y={130} textAnchor="middle" className="svg-caption">one task id carries the conversation from the first message to the artifact</text>
    </svg>
    <figcaption>Each step is a JSON-RPC call to /a2a, and each reply shows the state the task is in.</figcaption>
  </figure>;
}

export function RetryFlow() {
  const steps = ["Attempt", "Deadline?", "Retryable?", "Budget left?", "Back off"];
  return <figure className="retry-flow card" aria-label="Retry decision loop">
    <svg viewBox="0 0 760 170" role="img" aria-labelledby="retry-title">
      <title id="retry-title">Attempt, check the deadline, check whether the failure is retryable and budget remains, then back off</title>
      <path className="flow-track" d="M70 85 H690" />
      <path className="flow-pulse" d="M70 85 H690" />
      {steps.map((label, index) => {
        const x = 70 + index * 155;
        return <g key={label}>
          <rect x={x - 52} y={62} width={104} height={46} rx={10} className={index === 4 ? "node-back" : "node-step"} />
          <text x={x} y={90} textAnchor="middle" className="svg-label">{label}</text>
        </g>;
      })}
      <path className="flow-return" d="M690 118 C690 160 70 160 70 118" />
      <text x={380} y={156} textAnchor="middle" className="svg-caption">an unknown outcome stops the loop: it is reported, never retried</text>
    </svg>
    <figcaption>Only a deadline miss or a transient failure loops back, and only while the retry budget allows.</figcaption>
  </figure>;
}

export default function Knowledge({ page, module, setModule, source }: {
  page: string; module: string; setModule: (module: string) => void; source: string;
}) {
  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE / P23</span>
      <h1>{page}</h1><p>How an A2A specialist publishes its capabilities, runs typed tasks safely, and what this slice does not claim.</p></div>
    {page === "About this Project" && <>
      <article className="hero knowledge-hero"><div><span className="pill">CHAPTER 16 / INTEROPERABILITY</span>
        <h2>A specialist agent<br />other agents can<br />discover and delegate to.</h2>
        <p>An A2A-style agent that publishes an Agent Card, accepts typed tasks over JSON-RPC, pauses for input, honours deadlines and retry budgets, and records every decision.</p></div>
        <ShieldCheck size={100} strokeWidth={1} /></article>
      <h2 className="section-title">The task lifecycle</h2>
      <LifecycleLesson />
      <AgentFlow />
      <RetryFlow />
      <div className="knowledge-grid">
        <article className="card"><BookOpen className="teal" /><h2>Discovery is public, work is not</h2>
          <p>The card at /.well-known/agent.json needs no key. Every task call to /a2a needs X-API-Key, and the tenant comes from that key.</p></article>
        <article className="card"><Layers className="teal" /><h2>Pausing is a state, not a hang</h2>
          <p>input-required stores the question in the task. The follow-up with the same task id resumes the work, and the log shows each step.</p></article>
        <article className="card"><ShieldCheck className="teal" /><h2>Model output is a proposal</h2>
          <p>Summaries are validated for length, control characters and leakage before they are returned. Failed output is discarded, not repaired.</p></article>
        <article className="card"><CheckCircle2 className="teal" /><h2>Honest about gaps</h2>
          <p>Streaming, push notifications and live Azure calls are not offered or verified. The README and verification notes say so.</p></article>
      </div></>}
    {page === "Term Glossary" && <div className="glossary-grid">{glossary.map(([term, definition], index) =>
      <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
        <h2>{term}</h2><p>{definition}</p></article>)}</div>}
    {page === "Tools & Frameworks" && <div className="tools-grid">{tools.map(([name, description, tag]) =>
      <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
        <h2>{name}</h2><p>{description}</p></article>)}</div>}
    {page === "Code Explained" && <>
      <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
        <p>These are allowlisted backend modules, read from the API. Configuration, keys and environment files are never exposed.</p></div></div>
      <div className="tabs">{sourceModules.map((name) =>
        <button key={name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}.py</button>)}</div>
      <div className="code-caption">{moduleCaptions[module]}</div>
      <pre className="source-code"><code>{source || "Connect to the API to load source."}</code></pre>
    </>}
  </section>;
}
