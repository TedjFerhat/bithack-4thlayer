"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  Check,
  CheckCircle2,
  GitCompareArrows,
  ShieldAlert,
  Sparkles,
  Wrench,
  X,
} from "lucide-react";
import {
  ApiError,
  executeArbitrageProposalApi,
  listArbitrageProposalsApi,
  type ArbitrageProposalDetailOut,
} from "@/lib/api";
import { isGovernanceRole, useAuth } from "@/lib/auth";
import { formatTriggerType, formatUsageType } from "@/lib/formatters";
import { useI18n } from "@/lib/i18n";

function formatSlot(startIso: string, endIso: string): string {
  const s = new Date(startIso);
  const e = new Date(endIso);
  if (Number.isNaN(s.getTime()) || Number.isNaN(e.getTime())) {
    return `${startIso.slice(0, 16).replace("T", " ")} → ${endIso.slice(11, 16)}`;
  }
  const day = new Intl.DateTimeFormat("fr-FR", {
    weekday: "short",
    day: "2-digit",
    month: "short",
    timeZone: "Africa/Algiers",
  })
    .format(s)
    .replace(".", "");
  const sc = new Intl.DateTimeFormat("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Africa/Algiers",
  }).format(s);
  const ec = new Intl.DateTimeFormat("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Africa/Algiers",
  }).format(e);
  return `${day.charAt(0).toUpperCase() + day.slice(1)} • ${sc}–${ec}`;
}

export default function ArbitragePage() {
  const { user } = useAuth();
  const { t, locale } = useI18n();

  const [proposals, setProposals] = useState<ArbitrageProposalDetailOut[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const allowed = isGovernanceRole(user?.role);

  const loadProposals = useCallback(async () => {
    if (!allowed) return;
    try {
      const props = await listArbitrageProposalsApi("pending");
      setProposals(props);
    } catch {
      return;
    }
  }, [allowed]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadProposals();
    });
  }, [loadProposals]);

  async function handleExecute(
    prop: ArbitrageProposalDetailOut,
    action: "approve" | "reject",
  ) {
    setBusyId(prop.id);
    setFeedback(null);
    setSuccessMsg(null);
    try {
      await executeArbitrageProposalApi(
        prop.id,
        action,
        action === "reject" ? "Refus gouvernance" : undefined,
      );
      setProposals((prev) => prev.filter((p) => p.id !== prop.id));
      setSuccessMsg(
        action === "approve"
          ? `Arbitrage approuvé : réservation déplacée vers ${prop.proposed_room_code} et demande prioritaire confirmée en ${prop.original_room_code}.`
          : "Arbitrage rejeté et journalisé (RG-16).",
      );
    } catch (err) {
      setFeedback(
        err instanceof ApiError ? err.message : "Erreur exécution arbitrage.",
      );
    } finally {
      setBusyId(null);
    }
  }

  if (!allowed) {
    return (
      <div className="lg-panel flex items-center gap-3 rounded-2xl border border-[var(--ubma-crimson)] p-6 text-sm text-[var(--ubma-crimson)]">
        <ShieldAlert className="h-5 w-5 shrink-0" />
        <span>{t("arbitrageDenied")}</span>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl font-bold tracking-tight text-[var(--text-primary)]">
            {t("arbitrageTitle")}
          </h1>
          <p className="text-xs text-[var(--text-secondary)]">
            Conflits de priorité (RG-08) &amp; maintenance bloquante (RG-14) avec réallocation automatique
          </p>
        </div>
        <span className="rounded-xl bg-[var(--ubma-gold-soft)] px-3 py-1.5 font-mono text-xs font-bold text-[var(--ubma-gold)]">
          {proposals.length} conflit{proposals.length > 1 ? "s" : ""} actif
          {proposals.length > 1 ? "s" : ""}
        </span>
      </header>

      {successMsg ? (
        <div className="flex items-center justify-between rounded-2xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] px-4 py-3 text-xs font-semibold text-[var(--ubma-emerald)]">
          <span className="inline-flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            {successMsg}
          </span>
          <button type="button" onClick={() => setSuccessMsg(null)}>
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : null}

      {feedback ? (
        <div
          role="alert"
          className="rounded-xl bg-[var(--ubma-crimson-soft)] px-4 py-2.5 text-xs font-medium text-[var(--ubma-crimson)]"
        >
          {feedback}
        </div>
      ) : null}

      {proposals.length === 0 ? (
        <div className="lg-panel rounded-2xl p-10 text-center text-sm text-[var(--text-muted)]">
          Aucun conflit d&apos;arbitrage actif pour le moment.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {proposals.map((prop) => {
            const eqLabels = Object.entries(prop.proposed_room_equipment ?? {})
              .filter(([, v]) => Boolean(v))
              .map(([k]) => k.toUpperCase());
            const isMaint = prop.trigger_type === "maintenance_block";

            return (
              <article
                key={prop.id}
                className="lg-panel space-y-4 rounded-2xl border border-[var(--ubma-gold)]/40 p-5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-bold ${
                        isMaint
                          ? "bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]"
                          : "bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]"
                      }`}
                    >
                      {isMaint ? (
                        <Wrench className="h-3.5 w-3.5" />
                      ) : (
                        <GitCompareArrows className="h-3.5 w-3.5" />
                      )}
                      {formatTriggerType(prop.trigger_type, locale)}
                    </span>
                    <span className="rounded-lg bg-slate-100 px-2.5 py-1 font-mono text-xs font-bold text-[var(--text-primary)]">
                      {prop.original_room_code}
                      {prop.original_bloc_name ? ` · ${prop.original_bloc_name}` : ""}
                    </span>
                    <span className="text-xs font-medium text-[var(--text-secondary)]">
                      {formatSlot(prop.original_start, prop.original_end)}
                    </span>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <div className="rounded-xl border border-[var(--ubma-emerald)]/30 bg-[var(--ubma-emerald-soft)]/40 p-3.5">
                    <p className="font-mono text-[10px] font-bold uppercase tracking-wider text-[var(--ubma-emerald)]">
                      {isMaint ? "Déclencheur maintenance (RG-14)" : "Demande prioritaire (RG-08)"}
                    </p>
                    <p className="mt-1 text-sm font-bold text-[var(--text-primary)]">
                      {prop.priority_motif ?? "Demande prioritaire"}
                    </p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-[var(--text-secondary)]">
                      {prop.priority_usage_type ? (
                        <span className="rounded bg-white px-2 py-0.5 font-semibold text-[var(--ubma-emerald)]">
                          {formatUsageType(prop.priority_usage_type, locale)}
                        </span>
                      ) : null}
                      {prop.priority_headcount ? (
                        <span className="tabular-nums font-mono">
                          {prop.priority_headcount} pl.
                        </span>
                      ) : null}
                      {prop.priority_requester_role ? (
                        <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-bold text-slate-700">
                          {prop.priority_requester_role}
                        </span>
                      ) : null}
                    </div>
                  </div>

                  <div className="rounded-xl border border-[var(--ubma-crimson)]/25 bg-[var(--ubma-crimson-soft)]/35 p-3.5">
                    <p className="font-mono text-[10px] font-bold uppercase tracking-wider text-[var(--ubma-crimson)]">
                      Réservation déplacée
                    </p>
                    <p className="mt-1 text-sm font-bold text-[var(--text-primary)]">
                      {prop.displaced_motif}
                    </p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-[var(--text-secondary)]">
                      <span className="rounded bg-white px-2 py-0.5 font-semibold text-[var(--ubma-crimson)]">
                        {formatUsageType(prop.displaced_usage_type, locale)}
                      </span>
                      <span className="tabular-nums font-mono">
                        {prop.displaced_headcount} pl.
                      </span>
                      {prop.displaced_requester_role ? (
                        <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-bold text-slate-700">
                          {prop.displaced_requester_role}
                        </span>
                      ) : null}
                    </div>
                  </div>
                </div>

                <div className="space-y-2 rounded-xl border border-[var(--ubma-blue)]/30 bg-[var(--ubma-blue-soft)]/35 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 font-mono text-xs font-bold text-[var(--ubma-blue)]">
                      <Sparkles className="h-3.5 w-3.5" />
                      Réallocation automatique proposée
                    </span>
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className="font-mono font-bold text-[var(--text-primary)]">
                        {prop.original_room_code}
                      </span>
                      <ArrowRight className="h-3.5 w-3.5 text-[var(--ubma-blue)]" />
                      <span className="rounded-lg bg-[var(--ubma-emerald-soft)] px-2.5 py-0.5 font-mono font-bold text-[var(--ubma-emerald)]">
                        {prop.proposed_room_code}
                        {prop.proposed_bloc_name ? ` · ${prop.proposed_bloc_name}` : ""} ·{" "}
                        {prop.proposed_room_max_capacity} pl.
                      </span>
                      <span className="text-[11px] text-[var(--text-secondary)]">
                        {formatSlot(prop.proposed_start, prop.proposed_end)}
                      </span>
                    </div>
                  </div>
                  {eqLabels.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {eqLabels.map((eq) => (
                        <span
                          key={eq}
                          className="rounded bg-white px-2 py-0.5 font-mono text-[10px] font-semibold text-slate-700"
                        >
                          {eq}
                        </span>
                      ))}
                    </div>
                  ) : null}
                  <p className="text-xs leading-relaxed text-[var(--text-primary)]">
                    {prop.ai_reasoning}
                  </p>
                </div>

                <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
                  <button
                    type="button"
                    disabled={busyId === prop.id}
                    onClick={() => void handleExecute(prop, "reject")}
                    className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-[var(--glass-border-subtle)] px-4 text-xs font-semibold text-[var(--ubma-crimson)] transition hover:border-[var(--ubma-crimson)] disabled:opacity-50"
                  >
                    <X className="h-4 w-4" />
                    <span>Rejeter l&apos;arbitrage</span>
                  </button>
                  <button
                    type="button"
                    disabled={busyId === prop.id}
                    onClick={() => void handleExecute(prop, "approve")}
                    className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-xs font-semibold text-white transition hover:opacity-95 disabled:opacity-50"
                  >
                    <Check className="h-4 w-4" />
                    <span>Approuver &amp; Réallouer automatiquement</span>
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
