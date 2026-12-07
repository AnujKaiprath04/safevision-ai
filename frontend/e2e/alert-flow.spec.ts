import { execFileSync } from "node:child_process";
import path from "node:path";

import { expect, test } from "@playwright/test";

/**
 * The core loop for a safety officer: sign in, receive a live alert, open it, acknowledge and resolve it.
 * The alert is raised by backend/tests/e2e/raise_alert.py through the real rule engine, incident writer,
 * Redis and WebSocket; only the camera and detector are replaced by fixed detections.
 */
const PASSWORD = process.env.E2E_PASSWORD ?? "E2e-Admin-Pass-1";
const PYTHON = process.env.E2E_PYTHON ?? "python";
const BACKEND = path.resolve(import.meta.dirname, "../../backend");

function raiseAlert(): string {
  const out = execFileSync(PYTHON, ["-m", "tests.e2e.raise_alert"], { cwd: BACKEND, encoding: "utf8", env: process.env });
  return out.trim().split("\n").pop()!.trim();
}

test("officer signs in, gets a live alert, and resolves it", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("officer@safevision.example.com");
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/dashboard");

  // First sign-in shows the tour; skip it.
  const skip = page.getByRole("button", { name: "Skip tour" });
  if (await skip.waitFor({ timeout: 3000 }).then(() => true, () => false)) await skip.click();

  // Wait until the alert WebSocket is connected, then raise the alert.
  await expect(page.getByRole("button", { name: /Notifications/ })).toBeVisible();
  await page.waitForTimeout(1500);
  const id = raiseAlert();

  const toast = page.getByText(/High: No helmet|Critical: No helmet|Medium: No helmet/).first();
  await expect(toast).toBeVisible({ timeout: 10_000 });
  await page.getByRole("button", { name: "View" }).first().click();
  await page.waitForURL(`**/incidents/${id}`);

  await page.getByRole("button", { name: "Acknowledge" }).click();
  await expect(page.getByText("Acknowledged").first()).toBeVisible();

  await page.getByRole("button", { name: "Resolve" }).first().click();
  await page.getByLabel("Note").fill("E2E: worker given a helmet");
  await page.getByRole("dialog").getByRole("button", { name: "Resolve" }).click();
  await expect(page.getByText("Resolved").first()).toBeVisible();
  await expect(page.getByText("E2E: worker given a helmet")).toBeVisible();
});
