import { MochEApiError } from "@moch-e/sdk";

/** Human-readable message for any error, surfacing problem+json details. */
export function errMsg(err: unknown): string {
  if (err instanceof MochEApiError) {
    const base = err.problem.detail ?? err.problem.title;
    const allowed = err.problem.allowedTransitions;
    if (Array.isArray(allowed) && allowed.length > 0) {
      return `${base} Allowed: ${allowed.join(", ")}.`;
    }
    return base;
  }
  if (err instanceof Error) return err.message;
  return String(err);
}

/** Unwraps an openapi-fetch result; the SDK middleware has already turned
 * problem+json into a thrown MochEApiError. */
export function required<T>(data: T | undefined): T {
  if (data === undefined) throw new Error("The API returned an empty response.");
  return data;
}
