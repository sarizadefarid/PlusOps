import type { FieldValues, Path, UseFormSetError } from "react-hook-form";
import { normalizeApiError } from "@/services/api/errors";

/**
 * Puts DRF field errors (HTTP 400) on the matching form fields and returns the
 * message to show in the form's error banner: the general message, plus any
 * field messages that have no matching input.
 */
export function applyServerErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fields: readonly Path<T>[],
): string {
  const apiError = normalizeApiError(error);
  const unmatched: string[] = [];
  for (const [field, messages] of Object.entries(apiError.fieldErrors)) {
    if ((fields as readonly string[]).includes(field))
      setError(field as Path<T>, { message: messages.join(" ") });
    else unmatched.push(`${field.replace(/_/g, " ")}: ${messages.join(" ")}`);
  }
  if (unmatched.length) return unmatched.join(" · ");
  return Object.keys(apiError.fieldErrors).length ? "" : apiError.message;
}

/** "My Team!" → "my-team" (matches Django's SlugField alphabet). */
export function slugify(value: string): string {
  return value
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[^\w\s-]/g, "")
    .trim()
    .replace(/[\s_]+/g, "-")
    .replace(/-+/g, "-")
    .slice(0, 150);
}
