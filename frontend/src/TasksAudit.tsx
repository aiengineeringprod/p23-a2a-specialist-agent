import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { apiFetch, ApiFailure } from "./api";
import Lifecycle from "./LifecycleFigure";
import MessageThread from "./MessageThread";
import { visitedStates } from "./lifecycle";
import type { A2ATask, AuditEvent, Session, TaskSummary } from "./types";

export default function TasksAudit({ apiKey, session, refreshToken }: { apiKey: string; session: Session | null; refreshToken: number }) {
  const [tasks, setTasks] = useState<TaskSummary[]>([]);
  const [selected, setSelected] = useState<A2ATask | null>(null);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [auditNote, setAuditNote] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setTasks(await apiFetch<TaskSummary[]>("/api/v1/tasks?limit=20", apiKey));
      setError("");
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : "Could not load tasks");
    }
    if (session?.role === "operator") {
      try {
        setAudit(await apiFetch<AuditEvent[]>("/api/v1/audit?limit=25", apiKey));
        setAuditNote("");
      } catch (failure) {
        setAuditNote(failure instanceof ApiFailure ? failure.message : "Audit unavailable");
      }
    } else {
      setAudit([]);
      setAuditNote("The audit trail is visible to operators. Readers see their own tasks only.");
    }
  }, [apiKey, session]);

  useEffect(() => { void load(); }, [load, refreshToken]);

  const open = async (taskId: string) => {
    try {
      setSelected(await apiFetch<A2ATask>(`/api/v1/tasks/${taskId}`, apiKey));
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : "Could not open the task");
    }
  };

  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">WORKSPACE / TASKS</span>
      <h1>Tasks &amp; Audit</h1>
      <p>Tenant-scoped task history and the operator audit trail. Audit rows never contain message text.</p></div>
    {error && <div className="error-banner" role="alert">{error}</div>}
    <div className="row"><button className="secondary" onClick={() => { void load(); }}><RefreshCw size={15} /> Refresh</button></div>
    <div className="table-wrap"><table className="data-table" aria-label="Tasks">
      <thead><tr><th>Task</th><th>Skill</th><th>State</th><th>Caller</th><th>Updated</th></tr></thead>
      <tbody>{tasks.map((row) => <tr key={row.task_id}>
        <td><button className="link" onClick={() => { void open(row.task_id); }}><code>{row.task_id.slice(0, 8)}</code></button></td>
        <td>{row.skill_id}</td>
        <td><span className={`status-chip ${row.state === "completed" ? "good" : row.state === "input-required" ? "warn" : row.state === "failed" ? "bad" : ""}`}>{row.state}</span></td>
        <td>{row.caller_id}</td>
        <td>{new Date(row.updated_at).toLocaleTimeString()}</td>
      </tr>)}
      {tasks.length === 0 && <tr><td colSpan={5} className="muted">No tasks yet.</td></tr>}</tbody>
    </table></div>
    {selected && <>
      <h2 className="section-title">Task {selected.id.slice(0, 8)}</h2>
      <Lifecycle state={selected.status.state} visited={visitedStates(selected.metadata?.stateTransitions ?? [])} />
      <MessageThread history={selected.history ?? []} artifacts={selected.artifacts ?? []} />
    </>}
    <h2 className="section-title">Audit trail</h2>
    {auditNote && <p className="muted">{auditNote}</p>}
    {audit.length > 0 && <div className="table-wrap"><table className="data-table" aria-label="Audit events">
      <thead><tr><th>Action</th><th>Target</th><th>Outcome</th><th>Caller</th><th>Policy</th><th>When</th></tr></thead>
      <tbody>{audit.map((event) => <tr key={event.id}>
        <td><code>{event.action}</code></td><td><code>{event.target.slice(0, 12)}</code></td><td>{event.outcome}</td>
        <td>{event.caller_id}</td><td>{event.policy_version}</td><td>{new Date(event.created_at).toLocaleTimeString()}</td>
      </tr>)}</tbody>
    </table></div>}
  </section>;
}
