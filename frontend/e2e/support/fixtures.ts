import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test as base, type Page } from "@playwright/test";

// Must match backend/apps/accounts/management/commands/seed_e2e.py.
export const PASSWORD = "E2e-Strong-Password-2026!";
export const USERS = {
  owner: "owner@e2e.plusops.test",
  admin: "admin@e2e.plusops.test",
  member: "member@e2e.plusops.test",
  viewer: "viewer@e2e.plusops.test",
  outsider: "outsider@e2e.plusops.test",
} as const;
export type Role = keyof typeof USERS;
export const WORKSPACE = "E2E Workspace";
export const PROJECT = "Checkout API";

const mailDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../.mail");

/** Signs in through the real login form and waits until the app shell is shown. */
export async function login(page: Page, role: Role) {
  await page.goto("/login");
  await page.getByLabel("Email address").fill(USERS[role]);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: /sign in|log in/i }).click();
  await expect(page).not.toHaveURL(/\/login/);
}

/**
 * Returns the newest email sent to `recipient` (Django's file-based email
 * backend writes every message into e2e/.mail). Polls briefly because the
 * file is written while the request is still finishing.
 */
export async function latestEmailTo(recipient: string, timeoutMs = 10_000): Promise<string> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const files = readdirSync(mailDir)
      .map((name) => path.join(mailDir, name))
      .sort();
    for (const file of files.reverse()) {
      const content = readFileSync(file, "utf8");
      // A file may hold several messages; take the last one for this recipient.
      const messages = content.split(/^-{70,}$/m).filter((m) => m.includes(`To: ${recipient}`));
      if (messages.length) return messages[messages.length - 1];
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`No email to ${recipient} within ${timeoutMs} ms`);
}

/** Pulls a token out of an email: from a ?token= link, or the plain-text fallback. */
export function tokenFrom(email: string): string {
  const decoded = email.replace(/=\r?\n/g, "").replace(/=3D/g, "=");
  const link = decoded.match(/[?&]token=([A-Za-z0-9_-]+)/);
  if (link) return link[1];
  const plain = decoded.match(/token in the PlusOps API: (\S+)/);
  if (plain) return plain[1];
  throw new Error("No token found in email");
}

export const test = base;
export { expect };
