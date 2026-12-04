"use client";

import { Network } from "lucide-react";
import { useI18n } from "@/lib/i18n";

export default function InteropPlaceholderPage() {
  const { t } = useI18n();
  return (
    <section className="lg-panel space-y-3 rounded-2xl p-6">
      <div className="flex items-center gap-2.5">
        <Network className="h-5 w-5 text-[var(--ubma-blue)]" />
        <h1 className="text-lg font-semibold text-[var(--text-primary)]">
          {t("navInterop")} — {t("placeholderPart7Title")}
        </h1>
      </div>
      <p className="text-sm text-[var(--text-secondary)]">
        {t("placeholderPart7Body")}
      </p>
    </section>
  );
}
