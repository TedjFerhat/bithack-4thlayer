"use client";

import { useState, type FormEvent } from "react";
import { ArrowUpRight, Search, Sparkles, X } from "lucide-react";
import {
  ApiError,
  copilotSearchApi,
  type CopilotResponse,
  type CopilotRoomOut,
  type CopilotSuggestedBooking,
} from "@/lib/api";
import { useI18n } from "@/lib/i18n";

const EXAMPLE_PROMPTS: Record<"fr" | "ar" | "en", string[]> = {
  fr: [
    "Salle 40 places avec VP et accès PMR demain matin",
    "Amphi 120 places avec TBI pour examen",
    "Salle réunion 20 places climatisée avec réseau",
  ],
  ar: [
    "قاعة 40 مقعد مع عارض ودخول ذوي الهمم غدا صباحا",
    "مدرج 120 مقعد مع سبورة ذكية للامتحان",
  ],
  en: [
    "40 seat room with projector and wheelchair access tomorrow morning",
    "120 seat amphitheatre with smartboard for exam",
  ],
};

interface CopilotModalProps {
  open: boolean;
  onClose: () => void;
  onSelectRoom: (
    room: CopilotRoomOut,
    suggested?: CopilotSuggestedBooking | null,
  ) => void;
}

export function CopilotModal({
  open,
  onClose,
  onSelectRoom,
}: CopilotModalProps) {
  const { locale, t } = useI18n();
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [result, setResult] = useState<CopilotResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!open) return null;

  async function executeSearch(rawQuery: string) {
    const cleaned = rawQuery.trim();
    if (cleaned.length < 2) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await copilotSearchApi(cleaned, locale);
      setResult(res.data);
      setLatencyMs(res.latencyMs);
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.message : "Erreur Copilot ⌘K.",
      );
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    executeSearch(query);
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/70 px-4 pt-14 pb-6 backdrop-blur-sm sm:pt-20"
      role="dialog"
      aria-modal="true"
      aria-labelledby="copilot-modal-title"
    >
      <div className="lg-modal flex max-h-[84vh] w-full max-w-2xl flex-col overflow-hidden rounded-3xl">
        <div className="flex items-center justify-between border-b border-[var(--glass-border-subtle)] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]">
              <Sparkles className="h-4 w-4" />
            </div>
            <h2
              id="copilot-modal-title"
              className="text-sm font-semibold text-[var(--text-primary)]"
            >
              {t("copilotTitle")}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t("cancel")}
            className="flex h-9 w-9 items-center justify-center rounded-lg text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form
          onSubmit={handleSubmit}
          className="border-b border-[var(--glass-border-subtle)] px-5 py-3.5"
        >
          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute top-1/2 start-3.5 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t("copilotPlaceholder")}
                autoFocus
                className="min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent ps-10 pe-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
              />
            </div>
            <button
              type="submit"
              disabled={loading || query.trim().length < 2}
              className="min-h-[44px] shrink-0 rounded-xl bg-[var(--ubma-emerald-strong)] px-5 text-xs font-semibold text-white transition hover:opacity-95 disabled:opacity-50"
            >
              {loading ? "…" : t("copilotSearchBtn")}
            </button>
          </div>

          <div className="mt-2.5 flex flex-wrap gap-1.5">
            {EXAMPLE_PROMPTS[locale].map((sample) => (
              <button
                key={sample}
                type="button"
                onClick={() => {
                  setQuery(sample);
                  executeSearch(sample);
                }}
                className="lg-chip rounded-lg px-2.5 py-1 text-[11px] text-[var(--text-secondary)] transition hover:border-[var(--ubma-emerald)] hover:text-[var(--text-primary)]"
              >
                {sample}
              </button>
            ))}
          </div>
        </form>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {errorMsg ? (
            <p className="rounded-xl bg-[var(--ubma-crimson-soft)] px-3.5 py-2.5 text-xs font-medium text-[var(--ubma-crimson)]">
              {errorMsg}
            </p>
          ) : null}

          {!result && !loading ? (
            <p className="py-8 text-center text-sm text-[var(--text-muted)]">
              {t("copilotEmpty")}
            </p>
          ) : null}

          {result ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[var(--glass-border-subtle)] px-4 py-3">
                <p className="text-xs leading-relaxed text-[var(--text-primary)]">
                  {result.assistant_message}
                </p>
                {latencyMs !== null ? (
                  <span className="tabular-nums rounded-lg bg-[var(--ubma-emerald-soft)] px-2 py-1 font-mono text-[11px] font-semibold text-[var(--ubma-emerald)]">
                    {t("copilotLatency")}: {latencyMs} ms
                  </span>
                ) : null}
              </div>

              <div className="flex flex-wrap gap-1.5">
                {result.parsed_filters.min_capacity ? (
                  <span className="lg-chip tabular-nums rounded-lg px-2.5 py-1 font-mono text-[11px] text-[var(--text-secondary)]">
                    ≥ {result.parsed_filters.min_capacity} {t("capacityLabel")}
                  </span>
                ) : null}
                {result.parsed_filters.space_type ? (
                  <span className="lg-chip rounded-lg px-2.5 py-1 font-mono text-[11px] text-[var(--ubma-blue)]">
                    {result.parsed_filters.space_type}
                  </span>
                ) : null}
                {result.parsed_filters.equipment.map((eq) => (
                  <span
                    key={eq}
                    className="lg-chip rounded-lg px-2.5 py-1 font-mono text-[11px] uppercase text-[var(--ubma-emerald)]"
                  >
                    {eq}
                  </span>
                ))}
                <span className="lg-chip rounded-lg px-2.5 py-1 font-mono text-[11px] text-[var(--ubma-gold)]">
                  {result.parsed_filters.usage_type}
                </span>
              </div>

              <div className="space-y-2">
                {result.rooms.map((room) => (
                  <div
                    key={room.id}
                    className="lg-chip flex flex-wrap items-center justify-between gap-3 rounded-2xl px-4 py-3"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold text-[var(--ubma-emerald)]">
                          {room.code}
                        </span>
                        <span className="truncate text-sm font-medium text-[var(--text-primary)]">
                          {room.name}
                        </span>
                      </div>
                      <p className="tabular-nums mt-0.5 text-xs text-[var(--text-muted)]">
                        {room.space_type} · {room.max_capacity} {t("capacityLabel")}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        onSelectRoom(room, result.suggested_booking);
                        onClose();
                      }}
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl bg-[var(--ubma-emerald-strong)] px-3.5 text-xs font-semibold text-white transition hover:opacity-95"
                    >
                      {t("copilotReserveNow")}
                      <ArrowUpRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
