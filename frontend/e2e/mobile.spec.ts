import { expect, login, test } from "./support/fixtures";

// Runs in the "mobile" project (Pixel 7 viewport).
test.describe("mobile layout", () => {
  test("navigation lives in a drawer opened by the hamburger", async ({ page }) => {
    await login(page, "owner");
    const open = page.getByRole("button", { name: "Open navigation" });
    await expect(open).toBeVisible();
    await open.click();
    const nav = page.getByRole("navigation", { name: "Main navigation" });
    await expect(nav).toBeVisible();
    await nav.getByRole("link", { name: "Projects" }).click();
    await expect(page).toHaveURL(/\/projects/);
    await expect(page.getByRole("button", { name: "Open navigation" })).toBeVisible();
  });

  test("Escape closes the drawer", async ({ page }) => {
    await login(page, "owner");
    const open = page.getByRole("button", { name: "Open navigation" });
    const close = page.getByRole("button", { name: "Close navigation" });
    await open.click();
    await expect(open).toHaveAttribute("aria-expanded", "true");
    await expect(close).toBeInViewport();
    await page.keyboard.press("Escape");
    // The closed drawer slides off-canvas (still in the DOM, but inert).
    await expect(open).toHaveAttribute("aria-expanded", "false");
    await expect(close).not.toBeInViewport();
    await expect(open).toBeFocused();
  });

  for (const path of ["/dashboard", "/projects", "/issues", "/events", "/alerts", "/settings", "/help"]) {
    test(`no horizontal overflow on ${path}`, async ({ page }) => {
      await login(page, "owner");
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow).toBeLessThanOrEqual(1);
    });
  }
});
