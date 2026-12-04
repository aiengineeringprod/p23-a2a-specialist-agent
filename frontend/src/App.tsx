import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Activity, BookOpen, Braces, CircleHelp, Code2, Info, Layers, LogOut, Network, ShieldCheck, Terminal, X } from "lucide-react";
import { apiFetch, ApiFailure } from "./api";
import AgentCard from "./AgentCard";
import ApiExplorer from "./ApiExplorer";
import Console from "./Console";
import Knowledge from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import TasksAudit from "./TasksAudit";
import type { AgentCard as AgentCardData, Exchange, Session } from "./types";

const workspacePages = ["Agent Card", "Task Console", "Tasks & Audit"];
const knowledgePages = ["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"];
// Pages that need no API key. The Agent Card is public by design.
const openPages = ["Agent Card", "About this Project", "Tools & Frameworks", "Term Glossary", "API Explorer", "Check My Understanding"];
const pageIcons: Record<string, typeof Info> = {
  "Agent Card": Network, "Task Console": Terminal, "Tasks & Audit": Activity,
  "About this Project": Info, "Code Explained": Code2, "Tools & Frameworks": Layers,
  "Term Glossary": BookOpen, "API Explorer": Braces, "Check My Understanding": CircleHelp,
};

export default function App() {
  const [page, setPage] = useState("Agent Card");
  const [apiKey, setApiKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [card, setCard] = useState<AgentCardData | null>(null);
  const [cardError, setCardError] = useState("");
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [module, setModule] = useState("state_machine");
  const [source, setSource] = useState("");
  const [refreshToken, setRefreshToken] = useState(0);

  useEffect(() => {
    fetch("/.well-known/agent.json")
      .then((response) => { if (!response.ok) throw new Error(`Agent Card returned ${response.status}`); return response.json(); })
      .then((body: AgentCardData) => setCard(body))
      .catch((failure: unknown) => setCardError(failure instanceof Error ? failure.message : "Could not load the Agent Card"));
  }, []);

  const record = useCallback((exchange: Exchange) => {
    setExchanges((previous) => [exchange, ...previous].slice(0, 30));
    setRefreshToken((value) => value + 1);
  }, []);

  const loadSource = useCallback(async (key: string, name: string) => {
    try {
      const body = await apiFetch<{ source: string }>(`/api/v1/code/${name}`, key);
      setSource(body.source);
    } catch (failure) {
      setSource(failure instanceof Error ? failure.message : "Could not load source");
    }
  }, []);

  const connect = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      const who = await apiFetch<Session>("/api/v1/session", keyDraft);
      setApiKey(keyDraft); setKeyDraft(""); setSession(who);
      void loadSource(keyDraft, module);
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : "Connection failed");
    } finally { setBusy(false); }
  };

  const disconnect = () => {
    setApiKey(""); setSession(null); setExchanges([]); setSource(""); setError("");
  };

  const nav = (label: string, sub = false) => {
    const Icon = pageIcons[label] ?? Info;
    return <button key={label} className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
      aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
      <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}</button>;
  };

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-icon"><ShieldCheck size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
      <div className="project-switch"><span className="project-icon">23</span><div>A2A Specialist<small>Volume 05 / Project 23</small></div></div>
      <nav aria-label="Main navigation">
        <span className="nav-label">WORKSPACE</span>
        {workspacePages.map((label) => nav(label))}
        <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
        {knowledgePages.map((label) => nav(label, true))}
      </nav>
      <div className="sidebar-bottom">
        {nav("Check My Understanding")}
        <div className="environment"><span className={`connection-dot ${session ? "online" : ""}`} />
          <div>{session ? "Connected workspace" : "Workspace disconnected"}<small>{session ? `${session.tenant_id} · ${session.role}` : "Connect with your API key"}</small></div>
          {session && <button className="icon-button" aria-label="Disconnect" onClick={disconnect}><LogOut size={15} /></button>}</div>
      </div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div>Projects / <span>P23</span> / <strong>{page}</strong></div>
        <span className="top-label"><ShieldCheck size={14} /> Deny by default</span></header>
      <main>
        {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
        {!session && (!openPages.includes(page) || page === "Agent Card") && <form className="connection-card card" onSubmit={(event) => { void connect(event); }}>
          <div><strong>Connect to your workspace</strong><p>Use P23_OPERATOR_KEY or P23_READER_KEY from your local .env. The key stays in memory and is cleared on refresh.</p></div>
          <label className="sr-only" htmlFor="api-key">API key</label>
          <input id="api-key" type="password" autoComplete="off" placeholder="Enter your API key" value={keyDraft} onChange={(event) => setKeyDraft(event.target.value)} required />
          <button className="primary" disabled={busy}>{busy ? "Connecting..." : "Connect"}</button>
        </form>}

        {page === "Agent Card" && <AgentCard card={card} error={cardError} />}
        {page === "Task Console" && <Console apiKey={apiKey} skills={card?.skills ?? []} exchanges={exchanges} record={record} />}
        {page === "Tasks & Audit" && <TasksAudit apiKey={apiKey} session={session} refreshToken={refreshToken} />}
        {["About this Project", "Term Glossary", "Tools & Frameworks", "Code Explained"].includes(page) && <Knowledge
          page={page} module={module} source={source}
          setModule={(name) => { setModule(name); void loadSource(apiKey, name); }} />}
        {page === "API Explorer" && <ApiExplorer />}
        {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
      </main>
    </div>
  </div>;
}
