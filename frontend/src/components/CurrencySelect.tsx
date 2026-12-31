import { useCurrencies } from "../hooks/useCurrencies";
import { currencyLabel, UNKNOWN_CURRENCY } from "../utils/currency";

interface CurrencySelectProps {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  /** Text of the empty option, e.g. "All currencies" or "Select currency". */
  emptyLabel: string;
  /** Only currencies that can be assigned to a statement (excludes XXX). */
  supportedOnly?: boolean;
}

export function CurrencySelect({
  id,
  label,
  value,
  onChange,
  emptyLabel,
  supportedOnly = false,
}: CurrencySelectProps) {
  const query = useCurrencies();
  const options = (query.data ?? []).filter((c) => !supportedOnly || c.supported);

  const handleChange = (next: string) => {
    // Only values published by the registry are accepted.
    if (next === "" || options.some((c) => c.code === next)) onChange(next);
  };

  return (
    <div>
      <label htmlFor={id} className="block text-[11px] font-medium text-slate-500">
        {label}
      </label>
      <select
        id={id}
        value={value}
        disabled={query.isLoading}
        onChange={(e) => handleChange(e.target.value)}
        className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-slate-500 focus:outline-none disabled:opacity-60"
      >
        <option value="">{query.isLoading ? "Loading currencies..." : emptyLabel}</option>
        {options.map((c) => (
          <option key={c.code} value={c.code}>
            {c.code === UNKNOWN_CURRENCY ? currencyLabel(c.code) : `${c.code} — ${c.name}`}
          </option>
        ))}
      </select>
      {query.isError ? (
        <p role="alert" className="mt-1 text-[11px] text-rose-700">
          Could not load currencies.{" "}
          <button type="button" className="underline" onClick={() => void query.refetch()}>
            Retry
          </button>
        </p>
      ) : null}
    </div>
  );
}
