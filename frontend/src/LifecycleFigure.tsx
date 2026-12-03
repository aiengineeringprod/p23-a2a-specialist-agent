import { EDGES, LIFECYCLE_STATES, NODE_POSITIONS, isLifecycleState, statusLabel, type LifecycleState } from "./lifecycle";

const NODE_WIDTH = 132;
const NODE_HEIGHT = 46;

function reducedMotion(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** Curved edges for the pause loop, so working -> input-required and back are both visible. */
function edgePath(from: LifecycleState, to: LifecycleState): string {
  const a = NODE_POSITIONS[from];
  const b = NODE_POSITIONS[to];
  if (from === "working" && to === "input-required") return `M${a.x} ${a.y - 24} Q${(a.x + b.x) / 2} ${a.y - 70} ${b.x - 40} ${b.y + 20}`;
  if (from === "input-required" && to === "working") return `M${b.x - 40} ${b.y + 26} Q${(a.x + b.x) / 2} ${a.y + 10} ${a.x + 40} ${a.y + 22}`;
  return `M${a.x + 60} ${a.y} L${b.x - 60} ${b.y}`;
}

export default function Lifecycle({ state, visited }: { state: string; visited: string[] }) {
  const active: LifecycleState | null = isLifecycleState(state) ? state : null;
  const lit = new Set(visited);
  const edges: [LifecycleState, LifecycleState][] = [];
  for (const from of LIFECYCLE_STATES) for (const to of EDGES[from]) edges.push([from, to]);
  const live = active === "submitted" || active === "working";
  const motionPath = `M${NODE_POSITIONS.submitted.x} ${NODE_POSITIONS.submitted.y} L${NODE_POSITIONS.working.x} ${NODE_POSITIONS.working.y}`;

  return <figure className="card lifecycle-figure" aria-label="Task lifecycle">
    <svg viewBox="0 0 880 260" role="img" aria-labelledby="lifecycle-title">
      <title id="lifecycle-title">
        Task lifecycle: submitted, working, then input-required and back, ending in completed, canceled or failed. Current state: {active ? statusLabel(active) : "not started"}
      </title>
      {edges.map(([from, to]) => {
        const traversed = lit.has(from) && lit.has(to);
        return <path key={`${from}-${to}`} d={edgePath(from, to)} fill="none"
          className={`lifecycle-edge ${traversed ? "edge-lit" : ""}`} />;
      })}
      {live && !reducedMotion() && <circle r="6" className="pulse-dot">
        <animateMotion dur="2.4s" repeatCount="indefinite" path={motionPath} />
      </circle>}
      {LIFECYCLE_STATES.map((name) => {
        const { x, y } = NODE_POSITIONS[name];
        const className = name === active ? "node-current" : lit.has(name) ? "node-visited" : "node-idle";
        return <g key={name} data-state={name} className={className}>
          <rect x={x - NODE_WIDTH / 2} y={y - NODE_HEIGHT / 2} width={NODE_WIDTH} height={NODE_HEIGHT} rx={10} />
          <text x={x} y={y + 5} textAnchor="middle" className="svg-label">{statusLabel(name)}</text>
        </g>;
      })}
      <text x={440} y={248} textAnchor="middle" className="svg-caption">
        Terminal states have no exits: a canceled task never completes later.
      </text>
    </svg>
    <figcaption>
      <strong>Current: {active ? statusLabel(active) : "not started"}</strong> · path: {visited.length ? visited.map(statusLabel).join(" → ") : "not started"}
    </figcaption>
  </figure>;
}
