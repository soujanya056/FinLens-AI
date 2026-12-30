import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { UploadPage } from "../pages/UploadPage";
import * as statementService from "../services/statementService";

function renderUploadPage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <UploadPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("UploadPage (unit/component tests)", () => {
  it("selects a valid CSV file and displays it before upload", async () => {
    vi.spyOn(statementService, "fetchStatements").mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });

    renderUploadPage();
    const input = screen.getByTestId("statement-file-input");
    const file = new File(["Date,Description,Debit\n"], "synthetic.csv", {
      type: "text/csv",
    });

    fireEvent.change(input, { target: { files: [file] } });

    expect(screen.getByText("synthetic.csv")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /upload & extract/i })).toBeInTheDocument();
  });

  it("rejects unsupported file formats client-side", async () => {
    vi.spyOn(statementService, "fetchStatements").mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });

    renderUploadPage();
    const input = screen.getByTestId("statement-file-input");
    const badFile = new File(["hello"], "notes.txt", { type: "text/plain" });

    fireEvent.change(input, { target: { files: [badFile] } });

    expect(screen.getByRole("alert")).toHaveTextContent(/unsupported/i);
    expect(screen.queryByText("notes.txt")).not.toBeInTheDocument();
  });

  it("shows processing state and displays extraction results with link on success", async () => {
    vi.spyOn(statementService, "fetchStatements").mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });

    let resolveUpload: ((val: Awaited<ReturnType<typeof statementService.uploadStatements>>) => void) | undefined;
    vi.spyOn(statementService, "uploadStatements").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveUpload = resolve;
        }),
    );

    renderUploadPage();
    const input = screen.getByTestId("statement-file-input");
    const file = new File(["Date,Description,Debit\n"], "march.csv", { type: "text/csv" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: /upload & extract/i }));

    expect(await screen.findByText(/processing statements/i)).toBeInTheDocument();

    resolveUpload?.({
      total_files: 1,
      succeeded: 1,
      failed: 0,
      results: [
        {
          statement_id: "11111111-1111-1111-1111-111111111111",
          filename: "march.csv",
          status: "completed_with_warnings",
          extraction_mode: "ocr",
          opening_balance: "0.55",
          closing_balance: "-72.47",
          total_transactions: 12,
          warnings_count: 1,
          warnings: [
            { row_number: 4, code: "duplicate_transaction", message: "Possible duplicate row." },
          ],
          message: "Statement processed with 1 warning(s)",
          extraction_error: null,
        },
      ],
    });

    await waitFor(() => {
      expect(screen.getByText("Extraction Results")).toBeInTheDocument();
      expect(screen.getByText("OCR extraction")).toBeInTheDocument();
      expect(screen.getByText("0.55")).toBeInTheDocument();
      expect(screen.getByText("-72.47")).toBeInTheDocument();
      expect(screen.getByText("12 transactions")).toBeInTheDocument();
      expect(screen.getByText(/possible duplicate row/i)).toBeInTheDocument();
      expect(
        screen.getByRole("link", { name: /view extracted transactions/i }),
      ).toHaveAttribute("href", "/transactions?statementId=11111111-1111-1111-1111-111111111111");
    });
  });

  it("displays an error alert when upload fails", async () => {
    vi.spyOn(statementService, "fetchStatements").mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });
    vi.spyOn(statementService, "uploadStatements").mockRejectedValue(
      new Error("Network error"),
    );

    renderUploadPage();
    const input = screen.getByTestId("statement-file-input");
    const file = new File(["Date,Description,Debit\n"], "fail.csv", { type: "text/csv" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: /upload & extract/i }));

    await waitFor(() => {
      expect(screen.getByText("Statement upload failed")).toBeInTheDocument();
    });
  });
});
