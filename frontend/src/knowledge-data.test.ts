import { describe, expect, it } from "vitest";
import { glossary, quizzes, tools } from "./knowledge-data";

describe("knowledge content", () => {
  it("has at least four learning tracks", () => {
    expect(Object.keys(quizzes).length).toBeGreaterThanOrEqual(4);
  });

  it("gives every track seven questions with valid answer indexes and explanations", () => {
    for (const [track, questions] of Object.entries(quizzes)) {
      expect(questions, track).toHaveLength(7);
      for (const question of questions) {
        expect(question.options.length, question.prompt).toBeGreaterThanOrEqual(3);
        expect(question.correct).toBeGreaterThanOrEqual(0);
        expect(question.correct).toBeLessThan(question.options.length);
        expect(question.explanation.length, question.prompt).toBeGreaterThan(20);
      }
    }
  });

  it("has no duplicate prompts across the question bank", () => {
    const prompts = Object.values(quizzes).flat().map((question) => question.prompt);
    expect(new Set(prompts).size).toBe(prompts.length);
  });

  it("defines the glossary and tools with content in every row", () => {
    expect(glossary.length).toBeGreaterThanOrEqual(10);
    expect(glossary.every(([term, definition]) => term && definition.length > 20)).toBe(true);
    expect(tools.every(([name, description, tag]) => name && description && tag)).toBe(true);
  });

  it("includes the A2A term in the glossary", () => {
    expect(glossary.some(([term]) => term.startsWith("A2A"))).toBe(true);
  });
});
