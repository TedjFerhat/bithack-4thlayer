"use client";

import { BarChart3 } from "lucide-react";
import { useI18n } from "@/lib/i18n";

export default function ReportsPlaceholderPage() {
  const { t } = useI18n();
  return (
    <section className="lg-panel space-y-3 rounded-2xl p-6">
      <div className="flex items-center gap-2.5">
        <BarChart3 className="h-5 w-5 text-[var(--ubma-emerald)]" />
        <h1 className="text-lg font-semibold text-[var(--text-primary)]">
          {t("navReports")} — {t("placeholderPart7Title")}
        </h1>
      </div>
      <p className="text-sm text-[var(--text-secondary)]">
        {t("placeholderPart7Body")}
      </p>
    </section>
  );
}
