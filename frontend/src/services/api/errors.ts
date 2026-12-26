const GENERIC_FIELDS_MESSAGE = "Please correct the highlighted fields.";

/** Field name → messages, as returned by DRF validation errors (HTTP 400). */
export type FieldErrors = Record<string, string[]>;

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly details?: unknown;
  /** Per-field validation messages. `non_field_errors` and `detail` are folded into `message`. */
  readonly fieldErrors: FieldErrors;
  constructor(
    message: string,
    status: number,
    code?: string,
    details?: unknown,
    fieldErrors: FieldErrors = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.fieldErrors = fieldErrors;
  }

  /** Builds an error from a DRF response body: `{detail}`, `{non_field_errors}` or `{field: msg | msg[]}`. */
  static fromResponse(status: number, payload: unknown): ApiError {
    const body =
      payload && typeof payload === "object" && !Array.isArray(payload)
        ? (payload as Record<string, unknown>)
        : {};
    const code = typeof body.code === "string" ? body.code : undefined;
    const detail = typeof body.detail === "string" ? body.detail : undefined;
    const fieldErrors: FieldErrors = {};
    for (const [key, value] of Object.entries(body)) {
      if (key === "detail" || key === "code" || key === "messages") continue;
      const messages = flattenMessages(value);
      if (messages.length) fieldErrors[key] = messages;
    }
    // A bare ValidationError("…") from a service arrives as a JSON list.
    const listMessage = Array.isArray(payload) ? flattenMessages(payload)[0] : undefined;
    const nonField = fieldErrors.non_field_errors?.[0] ?? listMessage;
    delete fieldErrors.non_field_errors;

    let message: string;
    if (status === 429)
      message = detail
        ? `Too many attempts. ${detail}`
        : "Too many attempts. Please wait and try again.";
    else if (status >= 500)
      message = "The server encountered an error. Please try again shortly.";
    else
      message =
        detail ??
        nonField ??
        (Object.keys(fieldErrors).length
          ? GENERIC_FIELDS_MESSAGE
          : `Request failed (${status}).`);
    return new ApiError(message, status, code, payload, fieldErrors);
  }
}

function flattenMessages(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (Array.isArray(value)) return value.flatMap(flattenMessages);
  if (value && typeof value === "object")
    return Object.values(value).flatMap(flattenMessages);
  return [];
}

/**
 * One readable sentence for toasts: the message, plus field messages when the
 * message is only the generic "correct the highlighted fields".
 */
export function describeError(error: unknown): string {
  const apiError = normalizeApiError(error);
  const fields = Object.entries(apiError.fieldErrors);
  if (!fields.length || apiError.message !== GENERIC_FIELDS_MESSAGE) return apiError.message;
  return fields
    .map(([field, messages]) => `${field.replace(/_/g, " ")}: ${messages.join(" ")}`)
    .join(" · ");
}

export function normalizeApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  if (error instanceof Error) return new ApiError(error.message, 0);
  return new ApiError("An unexpected error occurred.", 0);
}
