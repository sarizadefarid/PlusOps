import { expect, login, PROJECT, test, USERS, WORKSPACE } from "./support/fixtures";

test.describe("workspace and RBAC", () => {
  test("owner sees the seeded workspace and its members", async ({ page }) => {
    await login(page, "owner");
    await expect(page.getByText(WORKSPACE).first()).toBeVisible();
    await page.goto("/settings/members");
    for (const role of ["admin", "member", "viewer"] as const) {
      await expect(page.getByText(USERS[role])).toBeVisible();
    }
  });

  test("owner can invite a teammate", async ({ page }) => {
    await login(page, "owner");
    await page.goto("/settings/members");
    const email = `invitee-${Date.now()}@e2e.plusops.test`;
    await page.getByLabel("Email to invite").fill(email);
    await page.getByRole("button", { name: /invite/i }).click();
    await expect(page.getByText(`Invitation sent to ${email}.`)).toBeVisible();
  });

  test("viewer cannot create projects or alert rules", async ({ page }) => {
    await login(page, "viewer");
    await page.goto("/projects");
    await expect(page.getByRole("button", { name: "Create project" })).toBeDisabled();
    await page.goto("/alerts");
    await expect(page.getByRole("button", { name: "Create alert" })).toBeDisabled();
  });

  test("viewer has no invite form", async ({ page }) => {
    await login(page, "viewer");
    await page.goto("/settings/members");
    await expect(page.getByText(USERS.owner)).toBeVisible();
    await expect(page.getByLabel("Email to invite")).toHaveCount(0);
  });

  test("outsider never sees another tenant's workspace or project", async ({ page }) => {
    await login(page, "outsider");
    await page.goto("/projects");
    await expect(page.getByRole("heading", { name: "Projects", exact: true })).toBeVisible();
    await expect(page.getByText(PROJECT)).toHaveCount(0);
    await expect(page.getByText(WORKSPACE)).toHaveCount(0);
  });
});
