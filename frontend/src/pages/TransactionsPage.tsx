import {
  ArrowDownUp,
  ChevronLeft,
  ChevronRight,
  Eye,
  FileUp,
  ListOrdered,
  RotateCcw,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { CategoryBadge } from "../components/CategoryBadge";
import { CurrencyConfirmation } from "../components/CurrencyConfirmation";
import { CurrencySelect } from "../components/CurrencySelect";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingState } from "../components/LoadingState";
import {
  useBatchCategorize,
  useCategories,
  useFilteredTransactions,
  useRecategorizeTransaction,
  useUpdateTransactionCategory,
} from "../hooks/useCategories";
import { useStatements } from "../hooks/useStatements";
import type { TransactionRecord, TransactionType } from "../types/statement";
import { cn } from "../utils/cn";
import { formatCurrency } from "../utils/currency";

const PAGE_SIZE = 25;

export function TransactionsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlStatementId = searchParams.get("statementId") ?? "";

  const [statementFilter, setStatementFilter] = useState(urlStatementId);
  const [searchInput, setSearchInput] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [transactionType, setTransactionType] = useState<TransactionType | "all">("all");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [currencyFilter, setCurrencyFilter] = useState("");
  const [sortBy, setSortBy] = useState<"date" | "amount">("date");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);

  const [editingTxId, setEditingTxId] = useState<string | null>(null);
  const [editCategory, setEditCategory] = useState("");
  const [detailTx, setDetailTx] = useState<TransactionRecord | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    setStatementFilter(urlStatementId);
  }, [urlStatementId]);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(searchInput.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    setPage(1);
  }, [statementFilter, debouncedSearch, categoryFilter, transactionType, startDate, endDate, currencyFilter, sortBy, sortOrder]);

  const statementsQuery = useStatements(1, 50);
  const categoriesQuery = useCategories();
  const availableStatements = (statementsQuery.data?.items ?? []).filter(
    (s) => s.status !== "failed",
  );
  const categories = categoriesQuery.data ?? [];

  const categoryColorMap = useMemo(() => {
    const map = new Map<string, string>();
    for (const cat of categories) {
      map.set(cat.name, cat.color);
    }
    return map;
  }, [categories]);

  const txQuery = useFilteredTransactions({
    statement_id: statementFilter || undefined,
    search: debouncedSearch || undefined,
    category: categoryFilter !== "all" ? categoryFilter : undefined,
    transaction_type: transactionType,
    start_date: startDate || undefined,
    end_date: endDate || undefined,
    currency: currencyFilter || undefined,
    sort_by: sortBy,
    sort_order: sortOrder,
    page,
    page_size: PAGE_SIZE,
  });

  const batchCategorizeMutation = useBatchCategorize();
  const updateCategoryMutation = useUpdateTransactionCategory();
  const recategorizeMutation = useRecategorizeTransaction();

  const handleStatementChange = (value: string) => {
    setStatementFilter(value);
    if (value) {
      setSearchParams({ statementId: value });
    } else {
      setSearchParams({});
    }
  };

  const handleStartEdit = (tx: TransactionRecord) => {
    setEditingTxId(tx.id);
    setEditCategory(tx.category || "Other");
    setActionError(null);
    setActionMessage(null);
  };

  const handleSaveCategory = async (txId: string) => {
    setActionError(null);
    setActionMessage(null);
    try {
      const updated = await updateCategoryMutation.mutateAsync({
        transactionId: txId,
        category: editCategory,
        confirmed: true,
      });
      setEditingTxId(null);
      if (detailTx?.id === updated.id) {
        setDetailTx(updated);
      }
      setActionMessage(`Category updated to "${updated.category}" and confirmed.`);
    } catch {
      setActionError("Failed to update transaction category. Please try again.");
    }
  };

  const handleResetCategory = async (txId: string) => {
    setActionError(null);
    setActionMessage(null);
    try {
      const updated = await recategorizeMutation.mutateAsync(txId);
      setEditingTxId(null);
      if (detailTx?.id === updated.id) {
        setDetailTx(updated);
      }
      setActionMessage(`Category reset via automatic rule engine to "${updated.category}".`);
    } catch {
      setActionError("Failed to recategorize transaction.");
    }
  };

  const handleBatchCategorize = async () => {
    setActionError(null);
    setActionMessage(null);
    try {
      const result = await batchCategorizeMutation.mutateAsync({
        statement_id: statementFilter || undefined,
        only_uncategorized: false,
      });
      setActionMessage(
        `Processed ${result.processed} transaction(s): ${result.updated} updated, ${result.skipped_manual} manual preserved.`,
      );
    } catch {
      setActionError("Batch categorization failed. Verify backend connectivity.");
    }
  };

  const toggleSort = (field: "date" | "amount") => {
    if (sortBy === field) {
      setSortOrder((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(field);
      setSortOrder("desc");
    }
  };

  const clearFilters = () => {
    setSearchInput("");
    setDebouncedSearch("");
    setCategoryFilter("all");
    setTransactionType("all");
    setStartDate("");
    setEndDate("");
    setCurrencyFilter("");
    setSortBy("date");
    setSortOrder("desc");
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
          description="Upload a bank statement in PDF, CSV, XLSX, or XLS format to extract, categorize, and search transactions."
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

  const totalPages = txQuery.data?.total_pages ?? 0;
  const items = txQuery.data?.items ?? [];
  const selectedStatement = availableStatements.find((s) => s.id === statementFilter);

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Transactions</h2>
            <p className="text-xs text-slate-500">
              Search, filter, sort, inspect details, and manually confirm or edit categories.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void handleBatchCategorize()}
            disabled={batchCategorizeMutation.isPending}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-60"
          >
            <Sparkles className="h-3.5 w-3.5 text-sky-600" aria-hidden="true" />
            {batchCategorizeMutation.isPending ? "Categorizing..." : "Auto-categorize"}
          </button>
        </div>

        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-6">
          <div className="lg:col-span-2">
            <label htmlFor="tx-search" className="block text-[11px] font-medium text-slate-500">
              Search description / reference
            </label>
            <div className="relative mt-1">
              <Search
                className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="tx-search"
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="e.g. Swiggy, Amazon, salary..."
                className="w-full rounded-lg border border-slate-300 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-900 focus:border-slate-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="tx-statement-filter"
              className="block text-[11px] font-medium text-slate-500"
            >
              Statement
            </label>
            <select
              id="tx-statement-filter"
              value={statementFilter}
              onChange={(e) => handleStatementChange(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-slate-500 focus:outline-none"
            >
              <option value="">All statements</option>
              {availableStatements.map((stmt) => (
                <option key={stmt.id} value={stmt.id}>
                  {stmt.original_filename}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="tx-category-filter"
              className="block text-[11px] font-medium text-slate-500"
            >
              Category
            </label>
            <select
              id="tx-category-filter"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-slate-500 focus:outline-none"
            >
              <option value="all">All categories</option>
              {categories.map((cat) => (
                <option key={cat.slug} value={cat.name}>
                  {cat.name}
                </option>
              ))}
              <option value="uncategorized">Uncategorized only</option>
            </select>
          </div>

          <div>
            <label htmlFor="tx-type-filter" className="block text-[11px] font-medium text-slate-500">
              Type
            </label>
            <select
              id="tx-type-filter"
              value={transactionType}
              onChange={(e) => setTransactionType(e.target.value as TransactionType | "all")}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-slate-500 focus:outline-none"
            >
              <option value="all">All types</option>
              <option value="debit">Debit</option>
              <option value="credit">Credit</option>
            </select>
          </div>

          <CurrencySelect
            id="tx-currency-filter"
            label="Currency"
            emptyLabel="All currencies"
            value={currencyFilter}
            onChange={setCurrencyFilter}
          />
        </div>

        {selectedStatement?.currency_status ? (
          <CurrencyConfirmation
            key={selectedStatement.id}
            statementId={selectedStatement.id}
            filename={selectedStatement.original_filename}
            meta={selectedStatement}
            warnings={selectedStatement.validation_warnings}
          />
        ) : null}

        <div className="flex flex-wrap items-end justify-between gap-3 border-t border-slate-100 pt-3">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label htmlFor="tx-start-date" className="block text-[11px] font-medium text-slate-500">
                From
              </label>
              <input
                id="tx-start-date"
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="mt-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-slate-500 focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="tx-end-date" className="block text-[11px] font-medium text-slate-500">
                To
              </label>
              <input
                id="tx-end-date"
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="mt-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-slate-500 focus:outline-none"
              />
            </div>
            <button
              type="button"
              onClick={clearFilters}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
            >
              Reset filters
            </button>
          </div>

          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-500">Sort by:</span>
            <button
              type="button"
              onClick={() => toggleSort("date")}
              className={cn(
                "inline-flex items-center gap-1 rounded-md border px-2.5 py-1 font-medium",
                sortBy === "date"
                  ? "border-slate-900 bg-slate-900 text-white"
                  : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50",
              )}
            >
              <ArrowDownUp className="h-3 w-3" aria-hidden="true" />
              Date {sortBy === "date" ? (sortOrder === "asc" ? "↑" : "↓") : ""}
            </button>
            <button
              type="button"
              onClick={() => toggleSort("amount")}
              className={cn(
                "inline-flex items-center gap-1 rounded-md border px-2.5 py-1 font-medium",
                sortBy === "amount"
                  ? "border-slate-900 bg-slate-900 text-white"
                  : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50",
              )}
            >
              <ArrowDownUp className="h-3 w-3" aria-hidden="true" />
              Amount {sortBy === "amount" ? (sortOrder === "asc" ? "↑" : "↓") : ""}
            </button>
          </div>
        </div>

        {actionMessage ? (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
            {actionMessage}
          </div>
        ) : null}
        {actionError ? (
          <div
            role="alert"
            className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
          >
            {actionError}
          </div>
        ) : null}
      </section>

      <section aria-label="Transactions table">
        {txQuery.isLoading ? (
          <LoadingState message="Loading transactions..." />
        ) : txQuery.isError ? (
          <ErrorState
            title="Could not load transactions"
            description="Check your filter values (e.g., date range) and ensure the API is running."
            onRetry={() => void txQuery.refetch()}
          />
        ) : items.length === 0 ? (
          <EmptyState
            icon={ListOrdered}
            title="No transactions match your filters"
            description="Adjust your search query, category, transaction type, currency, or date range."
          />
        ) : (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3">Description</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3 text-right">Amount</th>
                    <th className="px-4 py-3 text-right">Balance</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {items.map((tx) => {
                    const isEditing = editingTxId === tx.id;
                    const color = categoryColorMap.get(tx.category || "Other") ?? "#64748b";
                    return (
                      <tr key={tx.id} className="hover:bg-slate-50">
                        <td className="whitespace-nowrap px-4 py-3 text-xs tabular-nums text-slate-700">
                          {tx.transaction_date}
                        </td>
                        <td className="max-w-xs px-4 py-3">
                          <p className="truncate font-medium text-slate-900" title={tx.description}>
                            {tx.description}
                          </p>
                          <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
                            {tx.reference_number ? (
                              <span className="font-mono text-[10px] text-slate-500">
                                Ref: {tx.reference_number}
                              </span>
                            ) : null}
                            {tx.is_duplicate ? (
                              <span className="rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-800">
                                Possible duplicate
                              </span>
                            ) : null}
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          {isEditing ? (
                            <div className="flex flex-wrap items-center gap-1.5">
                              <select
                                aria-label={`Select category for ${tx.description}`}
                                value={editCategory}
                                onChange={(e) => setEditCategory(e.target.value)}
                                className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs text-slate-900"
                              >
                                {categories.map((cat) => (
                                  <option key={cat.slug} value={cat.name}>
                                    {cat.name}
                                  </option>
                                ))}
                              </select>
                              <button
                                type="button"
                                onClick={() => void handleSaveCategory(tx.id)}
                                disabled={updateCategoryMutation.isPending}
                                className="rounded-md bg-slate-900 px-2 py-1 text-[11px] font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                              >
                                Save
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditingTxId(null)}
                                className="rounded-md border border-slate-200 px-2 py-1 text-[11px] text-slate-600 hover:bg-slate-100"
                              >
                                Cancel
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() => handleStartEdit(tx)}
                              className="text-left hover:opacity-80"
                              title="Click to edit category"
                            >
                              <CategoryBadge
                                category={tx.category}
                                color={color}
                                method={tx.categorization_method}
                                confirmed={tx.is_category_confirmed}
                              />
                            </button>
                          )}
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
                        <td
                          className={cn(
                            "whitespace-nowrap px-4 py-3 text-right text-xs font-medium tabular-nums",
                            tx.transaction_type === "debit" ? "text-rose-700" : "text-emerald-700",
                          )}
                        >
                          {tx.transaction_type === "debit" ? "-" : "+"}
                          {formatCurrency(tx.amount, tx.currency)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-right text-xs tabular-nums text-slate-600">
                          {formatCurrency(tx.balance, tx.currency)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            {tx.categorization_method === "manual" || tx.is_category_confirmed ? (
                              <button
                                type="button"
                                onClick={() => void handleResetCategory(tx.id)}
                                disabled={recategorizeMutation.isPending}
                                className="rounded-md border border-slate-200 p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                                title="Reset to automatic categorization"
                                aria-label={`Reset category for ${tx.description}`}
                              >
                                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                              </button>
                            ) : null}
                            <button
                              type="button"
                              onClick={() => setDetailTx(tx)}
                              className="rounded-md border border-slate-200 p-1 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                              title="View transaction details"
                              aria-label={`View details for ${tx.description}`}
                            >
                              <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {totalPages > 1 ? (
              <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
                <span>
                  Page {page} of {totalPages} ({txQuery.data?.total ?? 0} total)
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

      {detailTx ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Transaction details"
        >
          <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                  Transaction Details
                </p>
                <h3 className="mt-1 text-base font-semibold text-slate-900">
                  {detailTx.description}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setDetailTx(null)}
                className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                aria-label="Close details"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <dl className="mt-5 grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs">
              <div>
                <dt className="text-slate-500">Date</dt>
                <dd className="mt-0.5 font-medium text-slate-900">{detailTx.transaction_date}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Type</dt>
                <dd className="mt-0.5 font-medium capitalize text-slate-900">
                  {detailTx.transaction_type}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Amount</dt>
                <dd className="mt-0.5 font-semibold text-slate-900">
                  {formatCurrency(detailTx.amount, detailTx.currency)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Balance</dt>
                <dd className="mt-0.5 font-medium text-slate-900">
                  {formatCurrency(detailTx.balance, detailTx.currency)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Category</dt>
                <dd className="mt-0.5 font-medium text-slate-900">{detailTx.category || "Other"}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Method / Confidence</dt>
                <dd className="mt-0.5 font-medium capitalize text-slate-900">
                  {detailTx.categorization_method}
                  {detailTx.categorization_confidence
                    ? ` (${Math.round(Number.parseFloat(detailTx.categorization_confidence) * 100)}%)`
                    : ""}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Confirmed</dt>
                <dd className="mt-0.5 font-medium text-slate-900">
                  {detailTx.is_category_confirmed ? "Yes" : "No"}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Reference Number</dt>
                <dd className="mt-0.5 font-mono text-slate-900">
                  {detailTx.reference_number ?? "—"}
                </dd>
              </div>
              <div className="col-span-2">
                <dt className="text-slate-500">Transaction ID</dt>
                <dd className="mt-0.5 break-all font-mono text-[11px] text-slate-700">
                  {detailTx.id}
                </dd>
              </div>
            </dl>

            <div className="mt-4 flex justify-end gap-2">
              {detailTx.categorization_method === "manual" || detailTx.is_category_confirmed ? (
                <button
                  type="button"
                  onClick={() => void handleResetCategory(detailTx.id)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Reset to auto
                </button>
              ) : null}
              <button
                type="button"
                onClick={() => setDetailTx(null)}
                className="rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
