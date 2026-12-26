import { expect, login, PROJECT, test } from "./support/fixtures";

test.describe("projects, events and issues", () => {
  test("project list shows the seeded project and opens its detail", async ({ page }) => {
    await login(page, "owner");
    await page.goto("/projects");
    await page.getByRole("link", { name: PROJECT }).first().click();
    await expect(page).toHaveURL(/\/projects\/[0-9a-f-]+/);
    await expect(page.getByRole("heading", { name: PROJECT })).toBeVisible();
  });

  test("member creates a project and receives its API keys once", async ({ page }) => {
    await login(page, "member");
    await page.goto("/projects");
    await page.getByRole("button", { name: "Create project" }).click();
    const name = `e2e-${Date.now()}`;
    await page.getByLabel("Project name").fill(name);
    await page.getByRole("dialog").getByRole("button", { name: /create/i }).click();
    await expect(page.getByRole("button", { name: /saved these keys/i })).toBeVisible();
    await page.getByRole("button", { name: /saved these keys/i }).click();
    await expect(page.getByText(name).first()).toBeVisible();
  });

  test("events page lists ingested events and opens details", async ({ page }) => {
    await login(page, "owner");
    await page.goto("/events");
    const row = page.getByText("PaymentGatewayTimeout: gateway did not respond").first();
    await expect(row).toBeVisible();
    await row.click();
    await expect(page.getByRole("dialog", { name: "Event details" })).toBeVisible();
  });

  test("errors are grouped into an issue that can be opened", async ({ page }) => {
    await login(page, "owner");
    await page.goto("/issues");
    const issue = page.getByRole("link", { name: /PaymentGatewayTimeout/ }).first();
    await expect(issue).toBeVisible();
    await issue.click();
    await expect(page).toHaveURL(/\/issues\/[0-9a-f-]+/);
  });
});

test.describe("alerts and analytics", () => {
  test("dashboard shows the seeded events in its key metrics", async ({ page }) => {
    await login(page, "owner");
    await page.goto("/dashboard");
    const metrics = page.getByRole("region", { name: "Key metrics" });
    await expect(metrics).toBeVisible();
    await expect(metrics.getByRole("link", { name: /Total events: [1-9]/ })).toBeVisible();
    await page.getByRole("button", { name: "Last 7 days" }).click();
    await expect(page.getByRole("button", { name: "Last 7 days" })).toHaveAttribute("aria-pressed", "true");
  });

  test("owner opens the create alert rule dialog", async ({ page }) => {
    await login(page, "owner");
    await page.goto("/alerts");
    await page.getByRole("button", { name: "Create alert" }).click();
    await expect(page.getByRole("dialog", { name: "Create alert rule" })).toBeVisible();
  });

  test("help page explains how to send the first event", async ({ page }) => {
    await login(page, "member");
    await page.getByRole("link", { name: "Help & Support" }).first().click();
    await expect(page.getByRole("heading", { name: "Help & Support" })).toBeVisible();
    await expect(page.getByText("/api/v1/ingest/events/").first()).toBeVisible();
  });
});
