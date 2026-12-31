export const UNKNOWN_CURRENCY = "XXX";

const EMPTY = "—";
const DECIMAL_RE = /^-?\d+(\.\d+)?$/;

/**
 * Format a decimal string from the API for display. No currency is ever assumed:
 * a missing or XXX currency is shown as unknown. The string is handed to Intl
 * unparsed, so no precision is lost to floating point.
 */
export function formatCurrency(
  value: string | number | null | undefined,
  currency?: string | null,
): string {
  if (value === null || value === undefined) return EMPTY;
  const text = String(value).trim();
  if (!DECIMAL_RE.test(text)) return EMPTY;
  const numeric = text as unknown as number;
  const code = (currency ?? "").trim().toUpperCase();
  const places = text.split(".")[1]?.length ?? 0;

  if (code && code !== UNKNOWN_CURRENCY) {
    try {
      // Intl supplies each currency's decimal places (none for JPY).
      return new Intl.NumberFormat(code === "INR" ? "en-IN" : "en-US", {
        style: "currency",
        currency: code,
      }).format(numeric);
    } catch {
      return `${code} ${text}`;
    }
  }
  const plain = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: places,
    maximumFractionDigits: places,
  }).format(numeric);
  return `${plain} (unknown currency)`;
}

export function currencyLabel(code: string): string {
  return code === UNKNOWN_CURRENCY ? "Unknown currency" : code;
}

/** Short axis labels. Lakh notation is used only for INR. */
export function formatAxisValue(value: number, currency?: string | null): string {
  if (currency === "INR" && Math.abs(value) >= 100000) return `${(value / 100000).toFixed(1)}L`;
  if (Math.abs(value) >= 1000000) return `${(value / 1000000).toFixed(1)}M`;
  if (Math.abs(value) >= 1000) return `${Number((value / 1000).toFixed(2))}k`;
  return `${value}`;
}

export function formatShortMonth(ym: string): string {
  const parts = ym.split("-");
  if (parts.length !== 2) return ym;
  const year = Number.parseInt(parts[0], 10);
  const month = Number.parseInt(parts[1], 10);
  if (!Number.isFinite(year) || !Number.isFinite(month)) return ym;
  const dt = new Date(Date.UTC(year, month - 1, 1));
  return dt.toLocaleDateString("en-IN", { month: "short", year: "2-digit", timeZone: "UTC" });
}

/** Label a trend period: "2026-03-05" (daily) or "2026-03" (monthly). */
export function formatPeriod(period: string): string {
  const day = /^(\d{4})-(\d{2})-(\d{2})$/.exec(period);
  if (!day) return formatShortMonth(period);
  const dt = new Date(Date.UTC(Number(day[1]), Number(day[2]) - 1, Number(day[3])));
  return dt.toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "2-digit",
    timeZone: "UTC",
  });
}
