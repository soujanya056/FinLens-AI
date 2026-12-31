import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  FileUp,
  Loader2,
  Trash2,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import { Fragment, useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { Link } from "react-router-dom";

import {
  CurrencyConfirmation,
  CurrencyStatusBadge,
} from "../components/CurrencyConfirmation";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingState } from "../components/LoadingState";
import {
  useDeleteStatement,
  useStatements,
  useUploadStatements,
} from "../hooks/useStatements";
import type { StatementStatus, StatementUploadItem } from "../types/statement";
import { apiErrorMessage } from "../utils/apiError";
import { cn } from "../utils/cn";
import { formatCurrency } from "../utils/currency";

const SUPPORTED_EXTENSIONS = [".pdf", ".csv", ".xlsx", ".xls"];
const MAX_FILE_SIZE_MB = 10;
const MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024;

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getFileExtension(filename: string): string {
  const dotIdx = filename.lastIndexOf(".");
  if (dotIdx < 0) return "";
  return filename.slice(dotIdx).toLowerCase();
}

function statusPillClasses(status: StatementStatus): string {
  switch (status) {
    case "completed":
      return "bg-emerald-50 text-emerald-700 border-emerald-200";
    case "completed_with_warnings":
      return "bg-amber-50 text-amber-800 border-amber-200";
    case "failed":
      return "bg-rose-50 text-rose-700 border-rose-200";
    case "processing":
      return "bg-sky-50 text-sky-700 border-sky-200";
    default:
      return "bg-slate-100 text-slate-700 border-slate-200";
  }
}

function formatStatusLabel(status: StatementStatus): string {
  switch (status) {
    case "completed":
      return "Completed";
    case "completed_with_warnings":
      return "Completed with warnings";
    case "failed":
      return "Failed";
    case "processing":
      return "Processing";
    default:
      return "Uploaded";
  }
}

function formatExtractionMode(mode?: string | null): string | null {
  switch (mode) {
    case "ocr":
      return "OCR extraction";
    case "mixed":
      return "Mixed (Text + OCR)";
    case "table":
    case "text_fallback":
      return "Text extraction";
    default:
      return null;
  }
}

function extractionModeClasses(mode?: string | null): string {
  if (mode === "ocr") {
    return "border-sky-200 bg-sky-50 text-sky-700";
  }
  if (mode === "mixed") {
    return "border-indigo-200 bg-indigo-50 text-indigo-700";
  }
  return "border-slate-200 bg-slate-50 text-slate-600";
}

export function UploadPage() {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [clientErrors, setClientErrors] = useState<string[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [uploadResults, setUploadResults] = useState<StatementUploadItem[]>([]);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [currencyRowId, setCurrencyRowId] = useState<string | null>(null);

  const uploadMutation = useUploadStatements((percent) => setUploadProgress(percent));
  const statementsQuery = useStatements(1, 20);
  const deleteMutation = useDeleteStatement();

  const addValidatedFiles = (incoming: FileList | File[]) => {
    const nextErrors: string[] = [];
    const accepted: File[] = [];

    for (const file of Array.from(incoming)) {
      const ext = getFileExtension(file.name);
      if (!SUPPORTED_EXTENSIONS.includes(ext)) {
        nextErrors.push(
          `'${file.name}' is unsupported. Allowed formats: PDF, CSV, XLSX, XLS.`,
        );
        continue;
      }
      if (file.size === 0) {
        nextErrors.push(`'${file.name}' is empty (0 bytes).`);
        continue;
      }
      if (file.size > MAX_FILE_SIZE_BYTES) {
        nextErrors.push(
          `'${file.name}' exceeds the ${MAX_FILE_SIZE_MB} MB file size limit.`,
        );
        continue;
      }
      accepted.push(file);
    }

    setClientErrors(nextErrors);
    if (accepted.length > 0) {
      setSelectedFiles((prev) => {
        const seen = new Set(prev.map((f) => `${f.name}:${f.size}:${f.lastModified}`));
        const merged = [...prev];
        for (const file of accepted) {
          const key = `${file.name}:${file.size}:${file.lastModified}`;
          if (!seen.has(key)) {
            merged.push(file);
            seen.add(key);
          }
        }
        return merged;
      });
      setUploadError(null);
    }
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    if (event.target.files) {
      addValidatedFiles(event.target.files);
      event.target.value = "";
    }
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (event.dataTransfer.files) {
      addValidatedFiles(event.dataTransfer.files);
    }
  };

  const removeSelectedFile = (index: number) => {
    setSelectedFiles((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleUpload = async () => {
    if (selectedFiles.length === 0) return;

    setUploadError(null);
    setUploadResults([]);
    setUploadProgress(0);

    try {
      const response = await uploadMutation.mutateAsync(selectedFiles);
      setUploadResults(response.results);
      setSelectedFiles([]);
    } catch (error) {
      setUploadError(
        apiErrorMessage(error, "Upload failed. Please verify the backend is running."),
      );
    } finally {
      setUploadProgress(0);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-semibold text-slate-900">Upload Bank Statements</h2>
            <p className="mt-1 text-sm text-slate-600">
              Extract, normalize, validate, and store transactions in PostgreSQL with
              Decimal precision.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5 text-[11px] font-medium text-slate-600">
            {["PDF", "CSV", "XLSX", "XLS"].map((fmt) => (
              <span
                key={fmt}
                className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5"
              >
                {fmt}
              </span>
            ))}
          </div>
        </div>

        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={cn(
            "mt-5 flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors",
            isDragging
              ? "border-sky-500 bg-sky-50"
              : "border-slate-300 bg-slate-50 hover:border-slate-400",
          )}
        >
          <div className="flex h-11 w-11 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 shadow-xs">
            <FileUp className="h-5 w-5" aria-hidden="true" />
          </div>
          <p className="mt-3 text-sm font-medium text-slate-900">
            Drag and drop bank statement files here
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Supported: PDF (text-based), CSV, XLSX, XLS — max {MAX_FILE_SIZE_MB} MB per file
          </p>

          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.csv,.xlsx,.xls"
            onChange={handleFileChange}
            className="hidden"
            data-testid="statement-file-input"
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="mt-4 inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-800 shadow-xs transition hover:bg-slate-100"
          >
            <Upload className="h-3.5 w-3.5" aria-hidden="true" />
            Choose files
          </button>
        </div>

        {clientErrors.length > 0 ? (
          <div
            className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800"
            role="alert"
          >
            <ul className="space-y-1">
              {clientErrors.map((err) => (
                <li key={err} className="flex items-start gap-2">
                  <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-600" />
                  <span>{err}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {selectedFiles.length > 0 ? (
          <div className="mt-5 space-y-3">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Selected Files ({selectedFiles.length})
              </p>
              <button
                type="button"
                onClick={() => setSelectedFiles([])}
                className="text-xs text-slate-500 hover:text-slate-700"
              >
                Clear all
              </button>
            </div>

            <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
              {selectedFiles.map((file, idx) => (
                <li
                  key={`${file.name}-${idx}`}
                  className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm"
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    {file.name.toLowerCase().endsWith(".pdf") ? (
                      <FileText className="h-4 w-4 shrink-0 text-rose-600" />
                    ) : (
                      <FileSpreadsheet className="h-4 w-4 shrink-0 text-emerald-600" />
                    )}
                    <span className="truncate font-medium text-slate-900">{file.name}</span>
                    <span className="shrink-0 text-xs text-slate-500">
                      {formatBytes(file.size)}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => removeSelectedFile(idx)}
                    disabled={uploadMutation.isPending}
                    className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                    aria-label={`Remove ${file.name}`}
                  >
                    <X className="h-4 w-4" />
                  </button>
                </li>
              ))}
            </ul>

            <div className="flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={() => void handleUpload()}
                disabled={uploadMutation.isPending}
                className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {uploadMutation.isPending ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    Processing statements...
                  </>
                ) : (
                  <>
                    <FileUp className="h-4 w-4" aria-hidden="true" />
                    Upload &amp; Extract
                  </>
                )}
              </button>
            </div>
          </div>
        ) : null}

        {uploadMutation.isPending ? (
          <div
            className="mt-5 rounded-lg border border-sky-200 bg-sky-50 p-4"
            role="status"
            aria-live="polite"
          >
            <div className="flex items-center justify-between text-xs font-medium text-sky-900">
              <span>
                {uploadProgress < 100
                  ? "Uploading statement(s)..."
                  : "Extracting and normalizing transactions..."}
              </span>
              <span>{uploadProgress}%</span>
            </div>
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-sky-200">
              <div
                className="h-full rounded-full bg-sky-600 transition-all duration-200"
                style={{ width: `${Math.max(5, uploadProgress)}%` }}
              />
            </div>
          </div>
        ) : null}

        {uploadError ? (
          <div className="mt-5">
            <ErrorState
              title="Statement upload failed"
              description={uploadError}
            />
          </div>
        ) : null}
      </section>

      {uploadResults.length > 0 ? (
        <section className="space-y-3" aria-label="Extraction results">
          <h3 className="text-sm font-semibold text-slate-900">Extraction Results</h3>
          <div className="space-y-3">
            {uploadResults.map((result, idx) => (
              <div
                key={`${result.statement_id ?? result.filename}-${idx}`}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="flex items-start gap-3">
                    {result.status === "failed" ? (
                      <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
                    ) : result.status === "completed_with_warnings" ? (
                      <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
                    ) : (
                      <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
                    )}
                    <div>
                      <p className="text-sm font-semibold text-slate-900">{result.filename}</p>
                      <p className="mt-0.5 text-xs text-slate-600">{result.message}</p>
                      {result.extraction_error ? (
                        <p className="mt-1.5 text-xs font-medium text-rose-700">
                          {result.extraction_error}
                        </p>
                      ) : null}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={cn(
                        "rounded-full border px-2.5 py-0.5 text-xs font-medium",
                        statusPillClasses(result.status),
                      )}
                    >
                      {formatStatusLabel(result.status)}
                    </span>
                    {formatExtractionMode(result.extraction_mode) ? (
                      <span
                        className={cn(
                          "rounded-md border px-2 py-0.5 text-xs font-medium",
                          extractionModeClasses(result.extraction_mode),
                        )}
                      >
                        {formatExtractionMode(result.extraction_mode)}
                      </span>
                    ) : null}
                    <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-700">
                      {result.total_transactions} transactions
                    </span>
                    {result.warnings_count > 0 ? (
                      <span className="rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
                        {result.warnings_count} warnings
                      </span>
                    ) : null}
                  </div>
                </div>

                {(result.opening_balance !== null && result.opening_balance !== undefined) ||
                (result.closing_balance !== null && result.closing_balance !== undefined) ? (
                  <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-600">
                    {result.opening_balance !== null && result.opening_balance !== undefined ? (
                      <span>
                        Opening balance:{" "}
                        <strong className="tabular-nums text-slate-900">
                          {result.currency
                            ? formatCurrency(result.opening_balance, result.currency)
                            : result.opening_balance}
                        </strong>
                      </span>
                    ) : null}
                    {result.closing_balance !== null && result.closing_balance !== undefined ? (
                      <span>
                        Closing balance:{" "}
                        <strong className="tabular-nums text-slate-900">
                          {result.currency
                            ? formatCurrency(result.closing_balance, result.currency)
                            : result.closing_balance}
                        </strong>
                      </span>
                    ) : null}
                  </div>
                ) : null}

                {result.warnings.length > 0 ? (
                  <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3">
                    <p className="text-xs font-semibold text-amber-900">Validation Warnings</p>
                    <ul className="mt-1.5 space-y-1 text-xs text-amber-800">
                      {result.warnings.slice(0, 10).map((warning, wIdx) => (
                        <li key={`${warning.code}-${wIdx}`}>
                          {warning.row_number ? `Row ${warning.row_number}: ` : ""}
                          {warning.message}
                        </li>
                      ))}
                      {result.warnings.length > 10 ? (
                        <li className="font-medium">
                          +{result.warnings.length - 10} more warning(s) recorded on the statement.
                        </li>
                      ) : null}
                    </ul>
                  </div>
                ) : null}

                {result.statement_id && result.status !== "failed" && result.currency_status ? (
                  <div className="mt-4">
                    <CurrencyConfirmation
                      statementId={result.statement_id}
                      filename={result.filename}
                      meta={result}
                      warnings={result.warnings}
                      onUpdated={(updated) =>
                        setUploadResults((prev) =>
                          prev.map((item) =>
                            item.statement_id === updated.id
                              ? {
                                  ...item,
                                  currency: updated.currency,
                                  currency_status: updated.currency_status,
                                  currency_source: updated.currency_source,
                                  currency_confidence: updated.currency_confidence,
                                  is_currency_confirmed: updated.is_currency_confirmed,
                                }
                              : item,
                          ),
                        )
                      }
                    />
                  </div>
                ) : null}

                {result.statement_id && result.status !== "failed" ? (
                  <div className="mt-4 flex justify-end">
                    <Link
                      to={`/transactions?statementId=${result.statement_id}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-800 transition hover:bg-slate-100"
                    >
                      View extracted transactions
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <section className="space-y-3" aria-label="Uploaded statements history">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Uploaded Statements</h3>
          <span className="text-xs text-slate-500">
            Stored securely in PostgreSQL &amp; ignored by Git
          </span>
        </div>

        {statementsQuery.isLoading ? (
          <LoadingState message="Loading uploaded statements..." />
        ) : statementsQuery.isError ? (
          <ErrorState
            title="Could not load uploaded statements"
            description="Ensure the backend API and PostgreSQL database are running."
            onRetry={() => void statementsQuery.refetch()}
          />
        ) : !statementsQuery.data || statementsQuery.data.items.length === 0 ? (
          <EmptyState
            icon={FileUp}
            title="No statements uploaded yet"
            description="Upload a synthetic or personal bank statement (PDF, CSV, XLSX, or XLS) above to extract transactions."
          />
        ) : (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3">File</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Currency</th>
                    <th className="px-4 py-3 text-right">Transactions</th>
                    <th className="px-4 py-3 text-right">Warnings</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {statementsQuery.data.items.map((stmt) => (
                    <Fragment key={stmt.id}>
                    <tr className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">{stmt.original_filename}</p>
                        <p className="text-xs text-slate-500">{formatBytes(stmt.file_size)}</p>
                      </td>
                      <td className="px-4 py-3 uppercase text-xs font-medium text-slate-600">
                        {stmt.file_type}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-col items-start gap-1">
                          <span
                            className={cn(
                              "rounded-full border px-2 py-0.5 text-xs font-medium",
                              statusPillClasses(stmt.status),
                            )}
                          >
                            {formatStatusLabel(stmt.status)}
                          </span>
                          {formatExtractionMode(stmt.extraction_mode) ? (
                            <span
                              className={cn(
                                "rounded border px-1.5 py-0.5 text-[10px] font-medium",
                                extractionModeClasses(stmt.extraction_mode),
                              )}
                            >
                              {formatExtractionMode(stmt.extraction_mode)}
                            </span>
                          ) : null}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-xs">
                        <div className="flex flex-col items-start gap-1">
                          <CurrencyStatusBadge meta={stmt} />
                          {stmt.status !== "failed" && stmt.currency_status ? (
                            <button
                              type="button"
                              aria-expanded={currencyRowId === stmt.id}
                              aria-label={`Set currency for ${stmt.original_filename}`}
                              onClick={() =>
                                setCurrencyRowId(currencyRowId === stmt.id ? null : stmt.id)
                              }
                              className="text-[11px] font-medium text-sky-700 underline"
                            >
                              {stmt.is_currency_confirmed ? "Change" : "Confirm"}
                            </button>
                          ) : null}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-slate-800">
                        {stmt.total_transactions}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-slate-600">
                        {stmt.warnings_count}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          {stmt.status !== "failed" ? (
                            <Link
                              to={`/transactions?statementId=${stmt.id}`}
                              className="rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                            >
                              View
                            </Link>
                          ) : null}
                          <button
                            type="button"
                            onClick={() => deleteMutation.mutate(stmt.id)}
                            disabled={deleteMutation.isPending}
                            className="rounded-md border border-rose-200 p-1.5 text-rose-600 hover:bg-rose-50 disabled:opacity-50"
                            aria-label={`Delete ${stmt.original_filename}`}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                    {currencyRowId === stmt.id ? (
                      <tr>
                        <td colSpan={7} className="px-4 pb-3">
                          <CurrencyConfirmation
                            statementId={stmt.id}
                            filename={stmt.original_filename}
                            meta={stmt}
                            warnings={stmt.validation_warnings}
                          />
                        </td>
                      </tr>
                    ) : null}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
