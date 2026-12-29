import { Activity } from "lucide-react";

import { PlaceholderPage } from "../components/PlaceholderPage";

export function AnomaliesPage() {
  return (
    <PlaceholderPage
      icon={Activity}
      title="Anomalies"
      subtitle="Review unusual transactions and spending deviations surfaced by statistical and ML anomaly detection."
      plannedCapabilities={[
        "Described accurately as anomaly detection—never as guaranteed fraud detection.",
        "Statistical thresholds and Scikit-learn models (e.g., Isolation Forest).",
        "Clear explanation of why each transaction was flagged for review.",
        "User feedback loop to mark expected irregular expenses.",
      ]}
    />
  );
}
