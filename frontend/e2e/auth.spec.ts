import { expect, latestEmailTo, login, PASSWORD, test, tokenFrom, USERS } from "./support/fixtures";

test.describe("authentication", () => {
  test("owner signs in and reaches the dashboard", async ({ page }) => {
    await login(page, "owner");
    await expect(page).toHaveURL(/\/dashboard/);
  });

  test("wrong password shows a generic error and stays on login", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Email address").fill(USERS.owner);
    await page.getByLabel("Password", { exact: true }).fill("not-the-password");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByText(/invalid email or password/i)).toBeVisible();
  });

  test("protected pages redirect anonymous visitors to login", async ({ page }) => {
    await page.goto("/projects");
    await expect(page).toHaveURL(/\/login/);
  });

  test("registration → email verification link → sign in", async ({ page }) => {
    const email = `new-${Date.now()}@e2e.plusops.test`;
    await page.goto("/register");
    await page.getByLabel("Email address").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByLabel("Confirm password").fill(PASSWORD);
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page).toHaveURL(/\/verify-email/);

    // An unverified account cannot sign in yet.
    const token = tokenFrom(await latestEmailTo(email));
    await page.goto(`/verify-email?email=${encodeURIComponent(email)}&token=${token}`);
    await expect(page).toHaveURL(/\/login/);

    await page.getByLabel("Email address").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).not.toHaveURL(/\/login/);
  });

  test("registering an existing address looks like a normal registration", async ({ page }) => {
    await page.goto("/register");
    await page.getByLabel("Email address").fill(USERS.viewer);
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByLabel("Confirm password").fill(PASSWORD);
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page).toHaveURL(/\/verify-email/);
  });

  test("forgot password → reset link → sign in with the new password", async ({ page }) => {
    const email = `reset-${Date.now()}@e2e.plusops.test`;
    // Create and verify a throwaway account so the seeded users stay intact.
    await page.goto("/register");
    await page.getByLabel("Email address").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByLabel("Confirm password").fill(PASSWORD);
    await page.getByRole("button", { name: "Create account" }).click();
    await page.goto(`/verify-email?email=${encodeURIComponent(email)}&token=${tokenFrom(await latestEmailTo(email))}`);
    await expect(page).toHaveURL(/\/login/);

    await page.goto("/forgot-password");
    await page.getByLabel("Email address").fill(email);
    await page.getByRole("button", { name: "Send reset link" }).click();
    await expect(page.getByText(/password reset instructions/i)).toBeVisible();

    const resetEmail = await latestEmailTo(email);
    expect(resetEmail).toMatch(/reset/i);
    const newPassword = "Brand-New-Password-2026!";
    await page.goto(`/reset-password?email=${encodeURIComponent(email)}&token=${tokenFrom(resetEmail)}`);
    await page.getByLabel("New password").fill(newPassword);
    const confirm = page.getByLabel("Confirm password");
    if (await confirm.count()) await confirm.fill(newPassword);
    await page.getByRole("button", { name: "Reset password" }).click();
    await expect(page).toHaveURL(/\/login/);

    await page.getByLabel("Email address").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(newPassword);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).not.toHaveURL(/\/login/);
  });
});
