import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { XCircle } from "lucide-react";
import { ApiFailure } from "./api";
import { buildMessage, buildRequest, classify, needsPolling, newMessageId, parseDataJson, postA2a } from "./jsonrpc";
import Lifecycle from "./LifecycleFigure";
import MessageThread from "./MessageThread";
import { statusLabel, visitedStates } from "./lifecycle";
import type { A2ATask, AgentSkill, Exchange } from "./types";

const DEFAULT_LINE_ITEMS = '{"line_items":[{"amount":"10.00"},{"amount":"5.50"}]}';

interface Props {
  apiKey: string;
  skills: AgentSkill[];
  exchanges: Exchange[];
  record: (exchange: Exchange) => void;
}

export default function Console({ apiKey, skills, exchanges, record }: Props) {
  const [skillId, setSkillId] = useState("summarize_document");
  const [text, setText] = useState("The payment service timed out at 09:12. Retries were exhausted. Customers saw errors for 14 minutes.");
  const [dataText, setDataText] = useState("");
  const [blocking, setBlocking] = useState(true);
  const [scenario, setScenario] = useState("");
  const [task, setTask] = useState<A2ATask | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const paused = task?.status.state === "input-required";
  const live = task !== null && !["completed", "failed", "canceled"].includes(task.status.state);
  const visited = task ? visitedStates(task.metadata?.stateTransitions ?? []) : [];

  const send = async (event?: FormEvent) => {
    event?.preventDefault();
    setError("");
    const parsed = parseDataJson(dataText);
    if (!parsed.ok) {
      setError(parsed.error);
      return;
    }
    const continuing = paused && task !== null;
    const messageId = newMessageId();
    const message = buildMessage({
      text,
      data: !continuing && Object.keys(parsed.value).length > 0 ? parsed.value : undefined,
      skillId: continuing ? undefined : skillId,
      taskId: continuing ? task.id : undefined,
      messageId,
      scenario: continuing || !scenario ? undefined : scenario,
      deadlineMs: continuing ? undefined : 1000,
      maxRetries: continuing ? undefined : 1,
    });
    const body = buildRequest("message/send", { message, configuration: { blocking } });
    setBusy(true);
    try {
      const reply = await postA2a(apiKey, body, messageId);
      record({ id: body.id, method: "message/send", httpStatus: reply.status, milliseconds: reply.milliseconds,
        request: body, response: reply.json, at: new Date().toLocaleTimeString() });
      const outcome = classify(reply.json as Parameters<typeof classify>[0]);
      if (outcome.kind === "task") {
        setTask(outcome.task);
        setText("");
      } else {
        setError(`${outcome.message} (${outcome.category}${outcome.retryable === null ? "" : outcome.retryable ? ", retryable" : ", not retryable"})`);
      }
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : "The request failed");
    } finally {
      setBusy(false);
    }
  };

  const callTask = async (method: "tasks/get" | "tasks/cancel", taskId: string) => {
    const body = buildRequest(method, { id: taskId });
    const reply = await postA2a(apiKey, body);
    record({ id: body.id, method, httpStatus: reply.status, milliseconds: reply.milliseconds,
      request: body, response: reply.json, at: new Date().toLocaleTimeString() });
    const outcome = classify(reply.json as Parameters<typeof classify>[0]);
    if (outcome.kind === "task") setTask(outcome.task);
    else setError(`${outcome.message} (${outcome.category})`);
  };

  // Poll tasks/get while the task is submitted or working. Stop on pause, completion or unmount.
  useEffect(() => {
    if (!task || !needsPolling(task) || !apiKey) return undefined;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      callTask("tasks/get", task.id).catch(() => { if (!cancelled) setError("Polling stopped: the task could not be read"); });
    }, 700);
    return () => { cancelled = true; window.clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [task, apiKey]);

  const cancel = async () => {
    if (!task) return;
    setError("");
    await callTask("tasks/cancel", task.id).catch(() => setError("Cancel failed"));
  };

  const reset = () => { setTask(null); setError(""); setText(""); setDataText(""); };

  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">WORKSPACE / A2A</span>
      <h1>Task Console</h1>
      <p>Send a typed task to the specialist. Watch the lifecycle, the thread, and the JSON-RPC exchange. Reconcile pauses for input.</p></div>
    <div className="console-layout">
      <form className="card composer" onSubmit={(event) => { void send(event); }} aria-label="Compose message">
        {!paused && <>
          <label>Skill
            <select aria-label="Skill" value={skillId} onChange={(event) => setSkillId(event.target.value)}>
              {skills.map((skill) => <option key={skill.id} value={skill.id}>{skill.name}</option>)}
            </select>
          </label>
          <label>Message text
            <textarea aria-label="Message text" rows={4} value={text} onChange={(event) => setText(event.target.value)} />
          </label>
          <label>Data part (JSON object)
            <textarea aria-label="Data part" rows={3} value={dataText} placeholder={DEFAULT_LINE_ITEMS}
              onChange={(event) => setDataText(event.target.value)} />
          </label>
          <div className="row">
            <label className="inline"><input type="checkbox" aria-label="Blocking" checked={blocking}
              onChange={(event) => setBlocking(event.target.checked)} /> Blocking</label>
            <label>Fault scenario
              <select aria-label="Fault scenario" value={scenario} onChange={(event) => setScenario(event.target.value)}>
                <option value="">none</option>
                <option value="transient_once">transient_once</option>
                <option value="timeout">timeout</option>
                <option value="unknown_outcome">unknown_outcome</option>
              </select>
            </label>
          </div>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Sending…" : "Send message"}</button>
        </>}
        {paused && <>
          <p className="callout"><strong>The specialist is waiting for you.</strong> {task?.status.message?.parts.map((p) => p.kind === "text" ? p.text : "").join(" ")}</p>
          <label>Your answer
            <textarea aria-label="Follow-up answer" rows={2} value={text} onChange={(event) => setText(event.target.value)} />
          </label>
          <button type="button" className="primary" disabled={busy || !text.trim()} onClick={() => { void send(); }}>
            {busy ? "Sending…" : "Send follow-up"}</button>
        </>}
        <div className="row">
          <button type="button" className="secondary" onClick={reset}>New task</button>
          {task && live && <button type="button" className="danger" onClick={() => { void cancel(); }}><XCircle size={15} /> Cancel task</button>}
        </div>
        {error && <p className="error-inline" role="alert">{error}</p>}
      </form>

      <div className="console-main">
        <p className="status-line" role="status" aria-live="polite">
          {task ? `Task ${statusLabel(task.status.state)}` : "No task yet"}
          {task?.metadata?.attempts ? ` · attempts ${task.metadata.attempts}` : ""}
        </p>
        <Lifecycle state={task?.status.state ?? ""} visited={task ? visited : []} />
        {task && <MessageThread history={task.history ?? []} artifacts={task.artifacts ?? []} />}
        {task?.metadata?.error && <div className="result-banner bad">
          <strong>{task.metadata.error.category}</strong>
          <p>{task.metadata.error.message} · retryable: {String(task.metadata.error.retryable)}</p>
        </div>}
        <div className="card exchange-log" aria-label="JSON-RPC exchange">
          <h3 className="subhead">JSON-RPC exchange</h3>
          {exchanges.length === 0 && <p className="muted">Each call to /a2a appears here with its request and response.</p>}
          {exchanges.slice(0, 6).map((exchange) => <details className="exchange-card" key={`${exchange.id}-${exchange.at}-${exchange.method}`} open={exchange.id === exchanges[0].id}>
            <summary><span className="method">{exchange.method}</span> HTTP {exchange.httpStatus} · {exchange.milliseconds} ms · {exchange.at}</summary>
            <div className="exchange-grid">
              <div><span className="eyebrow">Request</span><pre><code>{JSON.stringify(exchange.request, null, 2)}</code></pre></div>
              <div><span className="eyebrow">Response</span><pre><code>{JSON.stringify(exchange.response, null, 2)}</code></pre></div>
            </div>
          </details>)}
        </div>
      </div>
    </div>
  </section>;
}
