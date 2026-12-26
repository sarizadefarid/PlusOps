import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { User } from "@/types";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Full name if set, otherwise the email address. */
export function displayName(user: User): string {
  return [user.firstName, user.lastName].filter(Boolean).join(" ") || user.email;
}

/**
 * The in-app path to return to after sign-in, from router state set by the
 * route guard. Only same-app absolute paths are accepted (no "//host", "/\\host" or URLs).
 */
export function postLoginPath(state: unknown): string {
  const from = (state as { from?: unknown } | null)?.from;
  return typeof from === "string" && /^\/(?![/\\])/.test(from)
    ? from
    : "/dashboard";
}
