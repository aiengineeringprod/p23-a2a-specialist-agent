import type { A2AMessage, Artifact } from "./types";

/** Message parts are rendered as text nodes. Client and skill content is data and is never executed. */
export default function MessageThread({ history, artifacts }: { history: A2AMessage[]; artifacts: Artifact[] }) {
  return <section aria-label="Message thread" className="thread-panel">
    <h3 className="subhead">Message thread</h3>
    {history.length === 0 && <p className="muted">No messages yet. Send one to start a task.</p>}
    <ol className="thread">
      {history.map((message) => <li key={message.messageId} className={`bubble ${message.role}`}>
        <span className="eyebrow">{message.role === "user" ? "CLIENT" : "SPECIALIST"} · {message.messageId}</span>
        {message.parts.map((part, index) => part.kind === "text"
          ? <p key={index} className="bubble-text">{part.text}</p>
          : <pre key={index} className="data-part"><code>{JSON.stringify(part.data, null, 2)}</code></pre>)}
      </li>)}
    </ol>
    {artifacts.length > 0 && <div className="artifacts">
      <h3 className="subhead">Artifacts</h3>
      {artifacts.map((artifact) => <article className="card artifact" key={artifact.artifactId}>
        <span className="tag">{artifact.name}</span>
        {artifact.parts.map((part, index) => part.kind === "text"
          ? <p key={index}>{part.text}</p>
          : <pre key={index} className="data-part"><code>{JSON.stringify(part.data, null, 2)}</code></pre>)}
      </article>)}
    </div>}
  </section>;
}
