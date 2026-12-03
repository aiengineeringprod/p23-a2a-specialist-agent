import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const screenshots = process.env.P23_SCREENSHOT_DIR || fileURLToPath(new URL("../../docs/screenshots", import.meta.url));

test("drives the A2A console and documents the running application", async ({ page }) => {
  const key = process.env.P23_OPERATOR_KEY;
  if (!key) throw new Error("P23_OPERATOR_KEY is required for end-to-end testing");
  const failures: string[] = [];
  page.on("pageerror", (error) => failures.push(error.message));

  // The Agent Card is public: it loads before any key is entered.
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Agent Card", exact: true })).toBeVisible();
  await expect(page.locator(".skill-grid")).toContainText("reconcile_totals");
  await page.screenshot({ path: join(screenshots, "agent-card.png"), fullPage: true });

  await page.getByLabel("API key", { exact: true }).fill(key);
  await page.getByRole("button", { name: "Connect", exact: true }).click();
  await expect(page.getByText("Connected workspace")).toBeVisible();

  // A text task runs to completion, with the lifecycle and the thread visible.
  await page.getByRole("button", { name: "Task Console", exact: true }).click();
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Completed", { timeout: 15000 });
  await expect(page.locator(".thread")).toContainText("Customers saw errors");
  await expect(page.locator(".lifecycle-figure")).toContainText("Current: Completed");
  await page.screenshot({ path: join(screenshots, "task-console.png"), fullPage: true });

  // Reconcile pauses for input; the follow-up on the same task completes it.
  await page.getByLabel("Skill", { exact: true }).selectOption("reconcile_totals");
  await page.getByLabel("Message text", { exact: true }).fill("");
  await page.getByLabel("Data part", { exact: true }).fill('{"line_items":[{"amount":"10.00"},{"amount":"5.50"}]}');
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Input required", { timeout: 15000 });
  await expect(page.locator(".callout")).toContainText("waiting for you");
  await page.screenshot({ path: join(screenshots, "input-required.png"), fullPage: true });
  await page.getByLabel("Follow-up answer", { exact: true }).fill("expected total 15.50");
  await page.getByRole("button", { name: "Send follow-up", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Completed", { timeout: 15000 });
  await expect(page.locator(".artifacts")).toContainText("matched");

  // A non-blocking, faulted task can be canceled while it runs; it never completes afterwards.
  await page.getByRole("button", { name: "New task", exact: true }).click();
  await page.getByLabel("Skill", { exact: true }).selectOption("summarize_document");
  await page.getByLabel("Message text", { exact: true }).fill("Slow dependency. Cancel me while it runs.");
  await page.getByLabel("Blocking", { exact: true }).uncheck();
  await page.getByLabel("Fault scenario", { exact: true }).selectOption("timeout");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await expect(page.getByRole("button", { name: "Cancel task", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Cancel task", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Canceled", { timeout: 15000 });

  // Tasks and the audit trail (operator view).
  await page.getByRole("button", { name: "Tasks & Audit", exact: true }).click();
  await expect(page.getByRole("table", { name: "Tasks" })).toContainText("completed");
  await expect(page.getByRole("table", { name: "Audit events" })).toContainText("task.create");
  await page.screenshot({ path: join(screenshots, "tasks-audit.png"), fullPage: true });

  // Knowledge Base, in menu order.
  await page.getByRole("button", { name: "About this Project", exact: true }).click();
  await expect(page.getByRole("heading", { name: "About this Project" })).toBeVisible();
  await page.screenshot({ path: join(screenshots, "knowledge-base.png"), fullPage: true });
  await page.getByRole("button", { name: "Code Explained", exact: true }).click();
  await page.getByRole("button", { name: "executor.py", exact: true }).click();
  await expect(page.locator(".source-code")).toContainText("class TaskExecutor", { timeout: 15000 });
  await page.screenshot({ path: join(screenshots, "code-explained.png"), fullPage: true });
  await page.getByRole("button", { name: "Tools & Frameworks", exact: true }).click();
  await page.getByRole("button", { name: "Term Glossary", exact: true }).click();
  await expect(page.getByText("Agent Card", { exact: true }).first()).toBeVisible();
  await page.getByRole("button", { name: "API Explorer", exact: true }).click();
  await expect(page.getByRole("table", { name: "API operations" })).toContainText("/a2a");
  await page.screenshot({ path: join(screenshots, "api-explorer.png"), fullPage: true });

  // Check My Understanding sits at the bottom of the menu and grades a full track.
  await page.getByRole("button", { name: "Check My Understanding", exact: true }).click();
  const questions = page.locator(".question-list > article");
  await expect(questions).toHaveCount(7);
  for (let index = 0; index < 7; index += 1) {
    await questions.nth(index).locator(".answers button").first().click();
  }
  await page.getByRole("button", { name: /Check all 7 answers/ }).click();
  await expect(page.getByRole("status")).toContainText("correct");
  await page.screenshot({ path: join(screenshots, "understanding.png"), fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Agent Card", exact: true }).click();
  await page.screenshot({ path: join(screenshots, "mobile.png"), fullPage: true });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  expect(failures).toEqual([]);
});
