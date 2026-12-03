import { describe, expect, it } from "vitest";
import { EDGES, LIFECYCLE_STATES, NODE_POSITIONS, canMove, isLifecycleState, isTerminal, statusLabel, visitedStates } from "./lifecycle";

describe("lifecycle model", () => {
  it("lists the six emitted states once each", () => {
    expect(new Set(LIFECYCLE_STATES).size).toBe(6);
    expect(LIFECYCLE_STATES).toContain("input-required");
  });

  it("allows the documented happy path and the pause-and-resume loop", () => {
    expect(canMove("submitted", "working")).toBe(true);
    expect(canMove("working", "input-required")).toBe(true);
    expect(canMove("input-required", "working")).toBe(true);
    expect(canMove("working", "completed")).toBe(true);
  });

  it("refuses skipped or backwards moves", () => {
    expect(canMove("submitted", "completed")).toBe(false);
    expect(canMove("input-required", "completed")).toBe(false);
    expect(canMove("completed", "working")).toBe(false);
    expect(canMove("canceled", "working")).toBe(false);
  });

  it("refuses unknown states", () => {
    expect(canMove("working", "auth-required")).toBe(false);
    expect(isLifecycleState("unknown")).toBe(false);
  });

  it("treats completed, canceled and failed as terminal with no exits", () => {
    for (const state of ["completed", "canceled", "failed"] as const) {
      expect(isTerminal(state)).toBe(true);
      expect(EDGES[state]).toEqual([]);
    }
    expect(isTerminal("working")).toBe(false);
    expect(isTerminal("input-required")).toBe(false);
  });

  it("records the visited path from a transition log, without repeats", () => {
    const log = [{ to: "submitted" }, { to: "working" }, { to: "input-required" }, { to: "working" }, { to: "working" }, { to: "completed" }];
    expect(visitedStates(log)).toEqual(["submitted", "working", "input-required", "working", "completed"]);
  });

  it("ignores transitions to states the console does not draw", () => {
    expect(visitedStates([{ to: "rejected" }, { to: "working" }])).toEqual(["working"]);
  });

  it("gives every state a human label and a figure position", () => {
    for (const state of LIFECYCLE_STATES) {
      expect(statusLabel(state).length).toBeGreaterThan(0);
      expect(NODE_POSITIONS[state].x).toBeGreaterThan(0);
    }
    expect(statusLabel("input-required")).toBe("Input required");
  });
});
