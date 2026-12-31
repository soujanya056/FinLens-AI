import { useState } from "react";

import { useUpdateStatementCurrency } from "../hooks/useCurrencies";
import type { CurrencyMetadata, CurrencyStatus } from "../types/currency";
import type { StatementDetail, ValidationWarning } from "../types/statement";
import { apiErrorMessage } from "../utils/apiError";
import { cn } from "../utils/cn";
import { currencyLabel, UNKNOWN_CURRENCY } from "../utils/currency";
import { CurrencySelect } from "./CurrencySelect";

const STATUS: Record<CurrencyStatus, { label: string; tone: string }> = {
  detected: { label: "Detected", tone: "border-sky-200 bg-sky-50 text-sky-700" },
  uncertain: { label: "Needs confirmation", tone: "border-amber-200 bg-amber-50 text-amber-800" },
  unknown: { label: "Unknown", tone: "border-amber-200 bg-amber-50 text-amber-800" },
  unverified: { label: "Unverified", tone: "border-slate-200 bg-slate-100 text-slate-700" },
  confirmed: { label: "Manually confirmed", tone: "border-emerald-200 bg-emerald-50 text-emerald-700" },
};

const CURRENCY_WARNINGS = ["currency_needs_confirmation", "unknown_currency"];

export function CurrencyStatusBadge({ meta }: { meta: Partial<CurrencyMetadata> }) {
  if (!meta.currency || !meta.currency_status) return <span className="text-slate-400">—</span>;
  const status = STATUS[meta.currency_status] ?? STATUS.unknown;
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <span className="font-medium text-slate-900">{currencyLabel(meta.currency)}</span>
      <span className={cn("rounded-full border px-2 py-0.5 text-[11px] font-medium", status.tone)}>
        {status.label}
      </span>
    </span>
  );
}

interface CurrencyConfirmationProps {
  statementId: string;
  filename: string;
  meta: Partial<CurrencyMetadata>;
  warnings?: ValidationWarning[];
  onUpdated?: (statement: StatementDetail) => void;
}

/** Shows how a statement's currency was determined and lets the user set it. */
export function CurrencyConfirmation({
  statementId,
  filename,
  meta,
  warnings = [],
  onUpdated,
}: CurrencyConfirmationProps) {
  const mutation = useUpdateStatementCurrency();
  // Pre-fill only a detected or confirmed code; never suggest one otherwise.
  const trusted =
    (meta.currency_status === "detected" || meta.currency_status === "confirmed") &&
    meta.currency !== UNKNOWN_CURRENCY;
  const [choice, setChoice] = useState(trusted ? (meta.currency ?? "") : "");

  const confidence = meta.currency_confidence
    ? `${Math.round(Number.parseFloat(meta.currency_confidence) * 100)}% confidence`
    : null;
  const notes = meta.is_currency_confirmed
    ? []
    : warnings.filter((w) => CURRENCY_WARNINGS.includes(w.code));

  return (
    <div
      role="group"
      aria-label={`Currency for ${filename}`}
      className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600"
    >
      <p className="flex flex-wrap items-center gap-2">
        <span>Statement currency:</span>
        <CurrencyStatusBadge meta={meta} />
        {confidence ? <span>{confidence}</span> : null}
      </p>
      {notes.map((w) => (
        <p key={w.code} className="mt-1 text-amber-800">
          {w.message}
        </p>
      ))}
      <div className="mt-2 flex flex-wrap items-end gap-2">
        <CurrencySelect
          id={`currency-confirm-${statementId}`}
          label="Confirm or correct currency"
          emptyLabel="Select currency"
          supportedOnly
          value={choice}
          onChange={(value) => {
            setChoice(value);
            mutation.reset();
          }}
        />
        <button
          type="button"
          disabled={!choice || mutation.isPending}
          onClick={() =>
            mutation.mutate({ statementId, currency: choice }, { onSuccess: onUpdated })
          }
          className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-60"
        >
          {mutation.isPending ? "Saving..." : "Confirm currency"}
        </button>
      </div>
      <p className="mt-1.5 text-[11px] text-slate-500">
        Applies to the statement and all its transactions. Amounts are not changed or converted.
      </p>
      {mutation.isSuccess ? (
        <p role="status" className="mt-1.5 font-medium text-emerald-700">
          Currency saved as {mutation.data.currency}.
        </p>
      ) : null}
      {mutation.isError ? (
        <p role="alert" className="mt-1.5 font-medium text-rose-700">
          {apiErrorMessage(mutation.error, "Could not update the currency. Please try again.")}
        </p>
      ) : null}
    </div>
  );
}
