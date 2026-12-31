import axios from "axios";

/** Readable message from a FastAPI error, including 422 validation arrays. */
export function apiErrorMessage(error: unknown, fallback: string): string {
  if (!axios.isAxiosError(error)) return fallback;
  const detail: unknown = (error.response?.data as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item: { msg?: string }) => item?.msg)
      .filter(Boolean)
      .join("; ");
    if (messages) return messages;
  }
  return fallback;
}
