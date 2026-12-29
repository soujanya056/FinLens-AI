import { ChevronLeft, ChevronRight, FileUp, ListOrdered } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingState } from "../components/LoadingState";
import {
  useStatementSummary,
  useStatementTransactions,
  useStatements,
} from "../hooks/useStatements";
import type { TransactionType } from "../types/statement";
import { cn } from "../utils/cn";

const PAGE_SIZE = 25;

export function TransactionsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlStatementId = searchParams.get("statementId");

  const [transactionType, setTransactionType] = useState<TransactionType | "all">("all");
  const [page, setPage] = useState(1);

  const statementsQuery = useStatements(1, 50);
  const availableStatements = (statementsQuery.data?.items ?? []).filter(
    (s) => s.status !== "failed",
  );

  const selectedStatementId =
    urlStatementId || (availableStatements.length > 0 ? availableStatements[0].id : null);

  useEffect(() => {
    setPage(1);
  }, [selectedStatementId, transactionType]);

  const summaryQuery = useStatementSummary(selectedStatementId);
  const txQuery = useStatementTransactions({
    statementId: selectedStatementId,
    page,
    pageSize: PAGE_SIZE,
    transactionType,
  });

  const handleSelectStatement = (nextId: string) => {
    setSearchParams({ statementId: nextId });
  };

  if (statementsQuery.isLoading) {
    return <LoadingState message="Loading statements..." />;
  }

  if (statementsQuery.isError) {
    return (
      <ErrorState
        title="Unable to load statements"
        description="Confirm the backend API and PostgreSQL database are reachable."
        onRetry={() => void statementsQuery.refetch()}
      />
    );
  }

  if (availableStatements.length === 0) {
    return (
      <div className="mx-auto max-w-4xl space-y-6">
        <EmptyState
          icon={ListOrdered}
          title="No extracted transactions yet"
          description="Upload a bank statement in PDF, CSV, XLSX, or XLS format to extract and inspect normalized transactions."
        />
        <div className="flex justify-center">
          <Link
            to="/upload"
            className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
          >
            <FileUp className="h-4 w-4" aria-hidden="true" />
            Go to Upload Statements
          </Link>
        </div>
      </div>
    );
  }

  const summary = summaryQuery.data;
  const totalPages = txQuery.data?.total_pages ?? 0;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <section className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 flex-1">
          <label
            htmlFor="statement-selector"
            className="block text-xs font-medium uppercase tracking-wide text-slate-500"
          >
            Selected Statement
          </label>
          <select
            id="statement-selector"
            value={selectedStatementId ?? ""}
            onChange={(e) => handleSelectStatement(e.target.value)}
            className="mt-1.5 w-full max-w-md rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
          >
            {availableStatements.map((stmt) => (
              <option key={stmt.id} value={stmt.id}>
                {stmt.original_filename} ({stmt.total_transactions} rows)
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 p-1">
          {(["all", "debit", "credit"] as const).map((filter) => (
            <button
              key={filter}
              type="button"
              onClick={() => setTransactionType(filter)}
              className={cn(
                "rounded-md px-3 py-1.5 text-xs font-medium capitalize transition",
                transactionType === filter
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-600 hover:text-slate-900",
              )}
            >
              {filter}
            </button>
          ))}
        </div>
      </section>

      {summary ? (
        <section
          aria-label="Extraction summary"
          className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
        >
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs text-slate-500">Total Transactions</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">
              {summary.total_transactions}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-500">
              {summary.duplicate_count} flagged potential duplicate(s)
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs text-slate-500">Total Debits ({summary.debit_count})</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-rose-700">
              {summary.currency} {summary.total_debit}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs text-slate-500">Total Credits ({summary.credit_count})</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-emerald-700">
              {summary.currency} {summary.total_credit}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs text-slate-500">Warnings</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">
              {summary.warnings_count}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-500">Deterministic SQL totals</p>
          </div>
        </section>
      ) : null}

      <section aria-label="Extracted transactions table">
        {txQuery.isLoading ? (
          <LoadingState message="Loading extracted transactions..." />
        ) : txQuery.isError ? (
          <ErrorState
            title="Could not load transactions"
            description="Please verify the selected statement exists and the API is running."
            onRetry={() => void txQuery.refetch()}
          />
        ) : !txQuery.data || txQuery.data.items.length === 0 ? (
          <EmptyState
            icon={ListOrdered}
            title="No transactions match this filter"
            description="Try switching between All, Debit, and Credit filters."
          />
        ) : (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3">Description</th>
                    <th className="px-4 py-3">Ref</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3 text-right">Debit</th>
                    <th className="px-4 py-3 text-right">Credit</th>
                    <th className="px-4 py-3 text-right">Balance</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {txQuery.data.items.map((tx) => (
                    <tr key={tx.id} className="hover:bg-slate-50">
                      <td className="whitespace-nowrap px-4 py-3 text-xs tabular-nums text-slate-700">
                        {tx.transaction_date}
                      </td>
                      <td className="max-w-sm px-4 py-3">
                        <p className="truncate text-slate-900" title={tx.description}>
                          {tx.description}
                        </p>
                        {tx.is_duplicate ? (
                          <span className="mt-1 inline-flex rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 border border-amber-200">
                            Possible duplicate
                          </span>
                        ) : null}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-slate-500">
                        {tx.reference_number ?? "—"}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <span
                          className={cn(
                            "rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize",
                            tx.transaction_type === "debit"
                              ? "border-rose-200 bg-rose-50 text-rose-700"
                              : "border-emerald-200 bg-emerald-50 text-emerald-700",
                          )}
                        >
                          {tx.transaction_type}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums text-rose-700">
                        {tx.debit ? `${tx.currency} ${tx.debit}` : "—"}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums text-emerald-700">
                        {tx.credit ? `${tx.currency} ${tx.credit}` : "—"}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums text-slate-700">
                        {tx.balance ? `${tx.currency} ${tx.balance}` : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {totalPages > 1 ? (
              <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
                <span>
                  Page {page} of {totalPages} ({txQuery.data.total} total)
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                    Prev
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                  >
                    Next
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ) : null}
          </div>
        )}
      </section>
    </div>
  );
}
