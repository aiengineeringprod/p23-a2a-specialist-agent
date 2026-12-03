import { CheckCircle2, Fingerprint, Network, ShieldCheck } from "lucide-react";
import type { AgentCard as AgentCardData } from "./types";

export function DiscoveryFlow() {
  const steps = ["Client", "GET /.well-known/agent.json", "Agent Card", "POST /a2a", "Task"];
  return <figure className="card flow-figure" aria-label="Discovery then task exchange">
    <svg viewBox="0 0 820 150" role="img" aria-labelledby="discovery-title">
      <title id="discovery-title">A client reads the public Agent Card, then sends JSON-RPC to /a2a with its API key and receives a task</title>
      <path className="flow-track" d="M70 70 H750" />
      <path className="flow-pulse" d="M70 70 H750" />
      {steps.map((label, index) => {
        const x = 70 + index * 170;
        return <g key={label}>
          <rect x={x - 74} y={46} width={148} height={48} rx={10} className={index % 2 === 0 ? "node-step" : "node-back"} />
          <text x={x} y={74} textAnchor="middle" className="svg-label small">{label}</text>
        </g>;
      })}
      <text x={410} y={130} textAnchor="middle" className="svg-caption">discovery is public; every task call needs X-API-Key</text>
    </svg>
    <figcaption>The card tells a client where to send work and which skills exist. It does not grant access.</figcaption>
  </figure>;
}

export default function AgentCard({ card, error }: { card: AgentCardData | null; error: string }) {
  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">WORKSPACE / A2A</span>
      <h1>Agent Card</h1>
      <p>The public capability card for this specialist, read live from /.well-known/agent.json. It needs no key.</p></div>
    {error && <div className="error-banner" role="alert">{error}</div>}
    {!card && !error && <p className="muted">Loading the card…</p>}
    {card && <>
      <DiscoveryFlow />
      <div className="card-summary">
        <article className="card">
          <Network className="teal" />
          <h2>{card.name}</h2>
          <p>{card.description}</p>
          <dl className="facts">
            <div><dt>Protocol</dt><dd>A2A {card.protocolVersion}</dd></div>
            <div><dt>Transport</dt><dd>{card.preferredTransport}</dd></div>
            <div><dt>Endpoint</dt><dd><code>{card.url}</code></dd></div>
            <div><dt>Version</dt><dd>{card.version}</dd></div>
          </dl>
        </article>
        <article className="card">
          <ShieldCheck className="teal" />
          <h2>Capabilities</h2>
          <ul className="chip-list" aria-label="Declared capabilities">
            <li className={card.capabilities.streaming ? "chip on" : "chip"}>streaming {card.capabilities.streaming ? "on" : "off"}</li>
            <li className={card.capabilities.pushNotifications ? "chip on" : "chip"}>push {card.capabilities.pushNotifications ? "on" : "off"}</li>
            <li className={card.capabilities.stateTransitionHistory ? "chip on" : "chip"}>state history on</li>
          </ul>
          <h3 className="subhead">Security</h3>
          {Object.entries(card.securitySchemes ?? {}).map(([name, scheme]) => <p key={name} className="scheme">
            <Fingerprint size={15} /> <strong>{name}</strong>: {scheme.type} in {scheme.in}, header <code>{scheme.name}</code>
          </p>)}
        </article>
      </div>
      <h2 className="section-title">Skills</h2>
      <div className="skill-grid">{card.skills.map((skill) => <article className="card skill-card" key={skill.id}>
        <span className="tag">{skill.id}</span>
        <h3>{skill.name}</h3>
        <p>{skill.description}</p>
        <div className="chips">{skill.tags.map((tag) => <span className="chip" key={tag}>{tag}</span>)}</div>
        <p className="modes"><CheckCircle2 size={14} /> in: {skill.inputModes.join(", ")} · out: {skill.outputModes.join(", ")}</p>
        {skill.examples.map((example) => <p className="example" key={example}>e.g. {example}</p>)}
      </article>)}</div>
      <details className="card raw-card">
        <summary>Raw Agent Card JSON</summary>
        <pre className="source-code"><code>{JSON.stringify(card, null, 2)}</code></pre>
      </details>
    </>}
  </section>;
}
