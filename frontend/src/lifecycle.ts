/** The lifecycle the console animates. It mirrors backend/app/task/state_machine.py. */
export const LIFECYCLE_STATES = ["submitted", "working", "input-required", "completed", "canceled", "failed"] as const;
export type LifecycleState = (typeof LIFECYCLE_STATES)[number];

export const EDGES: Record<LifecycleState, readonly LifecycleState[]> = {
  submitted: ["working", "canceled", "failed"],
  working: ["input-required", "completed", "failed", "canceled"],
  "input-required": ["working", "canceled", "failed"],
  completed: [],
  canceled: [],
  failed: [],
};

export function isLifecycleState(value: string): value is LifecycleState {
  return (LIFECYCLE_STATES as readonly string[]).includes(value);
}

export function isTerminal(state: string): boolean {
  return isLifecycleState(state) && EDGES[state].length === 0;
}

export function canMove(from: string, to: string): boolean {
  return isLifecycleState(from) && isLifecycleState(to) && EDGES[from].includes(to);
}

/** Visited states in order, with consecutive repeats removed, from a transition log. */
export function visitedStates(transitions: readonly { to: string }[]): LifecycleState[] {
  const visited: LifecycleState[] = [];
  for (const { to } of transitions) {
    if (isLifecycleState(to) && visited[visited.length - 1] !== to) visited.push(to);
  }
  return visited;
}

export function statusLabel(state: string): string {
  switch (state) {
    case "submitted":
      return "Submitted";
    case "working":
      return "Working";
    case "input-required":
      return "Input required";
    case "completed":
      return "Completed";
    case "canceled":
      return "Canceled";
    case "failed":
      return "Failed";
    default:
      return state;
  }
}

/** Node centres for the lifecycle figure, in SVG user units (viewBox 0 0 880 260). */
export const NODE_POSITIONS: Record<LifecycleState, { x: number; y: number }> = {
  submitted: { x: 90, y: 130 },
  working: { x: 300, y: 130 },
  "input-required": { x: 510, y: 60 },
  completed: { x: 720, y: 60 },
  canceled: { x: 720, y: 130 },
  failed: { x: 720, y: 200 },
};
