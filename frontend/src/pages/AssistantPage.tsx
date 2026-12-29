import { Bot } from "lucide-react";

import { PlaceholderPage } from "../components/PlaceholderPage";

export function AssistantPage() {
  return (
    <PlaceholderPage
      icon={Bot}
      title="AI Assistant"
      subtitle="Ask natural-language questions about your financial data using an optional Gemini-powered assistant."
      plannedCapabilities={[
        "All numeric calculations executed deterministically outside the LLM.",
        "Grounded responses citing verified query results from PostgreSQL.",
        "Optional integration enabled only when GEMINI_API_KEY is configured.",
        "Privacy-conscious context handling with minimal data exposure.",
      ]}
    />
  );
}
