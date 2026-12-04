"use client";

import Link from "next/link";
import { ArrowLeft, Smartphone } from "lucide-react";
import { useI18n } from "@/lib/i18n";

export default function CampusMobilePlaceholderPage() {
  const { t } = useI18n();
  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <section className="lg-panel w-full max-w-md space-y-4 rounded-3xl p-6">
        <div className="flex items-center gap-2.5">
          <Smartphone className="h-5 w-5 text-[var(--ubma-emerald)]" />
          <h1 className="text-base font-semibold text-[var(--text-primary)]">
            {t("navCampus")} — {t("placeholderPart7Title")}
          </h1>
        </div>
        <p className="text-sm text-[var(--text-secondary)]">
          {t("placeholderPart7Body")}
        </p>
        <Link
          href="/map"
          className="lg-chip inline-flex min-h-[40px] items-center gap-2 rounded-xl px-4 text-xs font-semibold text-[var(--ubma-emerald)]"
        >
          <ArrowLeft className="h-4 w-4 rtl:rotate-180" />
          <span>{t("navMap")}</span>
        </Link>
      </section>
    </main>
  );
}
