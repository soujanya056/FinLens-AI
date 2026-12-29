import { FileUp } from "lucide-react";

import { PlaceholderPage } from "../components/PlaceholderPage";

export function UploadPage() {
  return (
    <PlaceholderPage
      icon={FileUp}
      title="Upload Statements"
      subtitle="Upload bank statements in PDF, CSV, Excel, or supported image formats for structured transaction extraction."
      plannedCapabilities={[
        "File type and size validation before persistence.",
        "Support for PDF, CSV, XLSX/XLS, and supported image formats.",
        "Extraction preview and validation prior to committing rows to PostgreSQL.",
        "Strict privacy: uploaded documents stay excluded from version control.",
      ]}
    />
  );
}
