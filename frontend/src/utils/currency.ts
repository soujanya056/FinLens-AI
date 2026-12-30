/**
 * Format a decimal string amount using locale-aware currency formatting.
 * Defaults to INR (en-IN formatting) for FinLens AI.
 */
export function formatCurrency(value: string | number | null | undefined, currency = "INR"): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  const numeric = typeof value === "number" ? value : Number.parseFloat(value);
  if (!Number.isFinite(numeric)) {
    return `${currency} ${value}`;
  }
  const locale = currency.toUpperCase() === "INR" ? "en-IN" : "en-US";
  try {
    return new Intl.NumberFormat(locale, {
      style: "currency",
      currency: currency.toUpperCase(),
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(numeric);
  } catch {
    return `${currency} ${numeric.toFixed(2)}`;
  }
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
