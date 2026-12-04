"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  Check,
  GitCompareArrows,
  ShieldAlert,
  X,
} from "lucide-react";
import {
  ApiError,
  decideReservationApi,
  executeArbitrageProposalApi,
  listArbitrageProposalsApi,
  listReservationsApi,
  type ArbitrageProposalDetailOut,
  type ReservationOut,
} from "@/lib/api";
import { isGovernanceRole, useAuth } from "@/lib/auth";
import { formatTriggerType } from "@/lib/formatters";
import { useI18n } from "@/lib/i18n";

export default function ArbitragePage() {
  const { user } = useAuth();
  const { t, locale } = useI18n();

  const [proposals, setProposals] = useState<ArbitrageProposalDetailOut[]>([]);
  const [pendingRes, setPendingRes] = useState<ReservationOut[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const allowed = isGovernanceRole(user?.role);

  const loadQueues = useCallback(async () => {
    if (!allowed) return;
    try {
      const [props, dem] = await Promise.all([
        listArbitrageProposalsApi("pending"),
        listReservationsApi("demandee"),
      ]);
      setProposals(props);
      setPendingRes(dem);
    } catch {
      return;
    }
  }, [allowed]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadQueues();
    });
  }, [loadQueues]);

  async function handleExecute(id: string, action: "approve" | "reject") {
    setBusyId(id);
    setFeedback(null);
    try {
      await executeArbitrageProposalApi(
        id,
        action,
        action === "reject" ? "Refus gouvernance" : undefined,
      );
      setProposals((prev) => prev.filter((p) => p.id !== id));
    } catch (err) {
      setFeedback(
        err instanceof ApiError ? err.message : "Erreur exécution arbitrage.",
      );
    } finally {
      setBusyId(null);
    }
  }

  async function handleStandardDecision(
    id: string,
    action: "confirm" | "refuse",
  ) {
    setBusyId(id);
    setFeedback(null);
    try {
      await decideReservationApi(id, {
        action,
        reason: action === "refuse" ? "Refus gouvernance" : undefined,
      });
      setPendingRes((prev) => prev.filter((r) => r.id !== id));
    } catch (err) {
      setFeedback(
        err instanceof ApiError ? err.message : "Erreur validation.",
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
      <header>
        <h1 className="text-xl font-semibold tracking-tight text-[var(--text-primary)]">
          {t("arbitrageTitle")}
        </h1>
        <p className="text-xs text-[var(--text-secondary)]">
          {t("arbitrageSubtitle")}
        </p>
      </header>

      {feedback ? (
        <div
          role="alert"
          className="rounded-xl bg-[var(--ubma-crimson-soft)] px-4 py-2.5 text-xs font-medium text-[var(--ubma-crimson)]"
        >
          {feedback}
        </div>
      ) : null}

      <section className="space-y-3">
        {proposals.length === 0 ? (
          <div className="lg-panel rounded-2xl p-8 text-center text-sm text-[var(--text-muted)]">
            {t("arbitrageEmpty")}
          </div>
        ) : (
          proposals.map((prop) => (
            <article
              key={prop.id}
              className="lg-panel space-y-4 rounded-2xl p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <GitCompareArrows className="h-4 w-4 text-[var(--ubma-gold)]" />
                  <span
                    className={`rounded-lg px-2.5 py-1 font-mono text-[11px] font-semibold ${
                      prop.trigger_type === "maintenance_block"
                        ? "bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]"
                        : "bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]"
                    }`}
                  >
                    {formatTriggerType(prop.trigger_type, locale)}
                  </span>
                  <span className="tabular-nums font-mono text-xs text-[var(--text-muted)]">
                    {prop.displaced_headcount} {t("capacityLabel")}
                  </span>
                </div>
                <span className="text-[11px] font-medium text-[var(--text-secondary)]">
                  {prop.same_building ? t("sameBuilding") : t("otherBuilding")}
                </span>
              </div>

              <div className="grid grid-cols-1 items-center gap-3 border-y border-[var(--glass-border-subtle)] py-3 md:grid-cols-[1fr_auto_1fr]">
                <div className="px-1">
                  <p className="font-mono text-xs font-bold text-[var(--ubma-crimson)]">
                    {prop.original_room_code}
                  </p>
                  <p className="mt-0.5 truncate text-xs text-[var(--text-primary)]">
                    {prop.displaced_motif}
                  </p>
                  <p className="tabular-nums mt-1 font-mono text-[11px] text-[var(--text-muted)]">
                    {prop.original_start.slice(0, 16).replace("T", " ")}
                  </p>
                </div>

                <div className="flex justify-center text-[var(--ubma-emerald)]">
                  <ArrowRight className="h-5 w-5 rtl:rotate-180" />
                </div>

                <div className="border-s border-[var(--ubma-emerald)] ps-3">
                  <p className="font-mono text-xs font-bold text-[var(--ubma-emerald)]">
                    {prop.proposed_room_code} ({prop.proposed_room_max_capacity}{" "}
                    {t("capacityLabel")})
                  </p>
                  <p className="tabular-nums mt-1 font-mono text-[11px] text-[var(--text-secondary)]">
                    {prop.proposed_start.slice(0, 16).replace("T", " ")} →{" "}
                    {prop.proposed_end.slice(11, 16)}
                  </p>
                </div>
              </div>

              <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                {prop.ai_reasoning}
              </p>

              <div className="flex flex-wrap items-center justify-end gap-2">
                <button
                  type="button"
                  disabled={busyId === prop.id}
                  onClick={() => handleExecute(prop.id, "reject")}
                  className="lg-chip inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border-[var(--ubma-crimson)] px-4 text-xs font-semibold text-[var(--ubma-crimson)] disabled:opacity-50"
                >
                  <X className="h-3.5 w-3.5" />
                  {t("arbitrageReject")}
                </button>
                <button
                  type="button"
                  disabled={busyId === prop.id}
                  onClick={() => handleExecute(prop.id, "approve")}
                  className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-xs font-semibold text-white disabled:opacity-50"
                >
                  <Check className="h-3.5 w-3.5" />
                  {t("arbitrageApproveAuto")}
                </button>
              </div>
            </article>
          ))
        )}
      </section>

      {pendingRes.length > 0 ? (
        <section className="space-y-3">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            {t("arbitragePendingQueue")} ({pendingRes.length})
          </h2>
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
            {pendingRes.map((res) => (
              <div
                key={res.id}
                className="lg-chip flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-[var(--text-primary)]">
                    {res.motif}
                  </p>
                  <p className="tabular-nums font-mono text-[11px] text-[var(--text-muted)]">
                    {res.usage_type} · {res.headcount} {t("capacityLabel")} ·{" "}
                    {res.start_time.slice(0, 16).replace("T", " ")}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={busyId === res.id}
                    onClick={() => handleStandardDecision(res.id, "refuse")}
                    className="lg-chip min-h-[36px] rounded-xl px-3 text-xs font-semibold text-[var(--ubma-crimson)]"
                  >
                    {t("arbitrageRefuse")}
                  </button>
                  <button
                    type="button"
                    disabled={busyId === res.id}
                    onClick={() => handleStandardDecision(res.id, "confirm")}
                    className="min-h-[36px] rounded-xl bg-[var(--ubma-emerald-strong)] px-3 text-xs font-semibold text-white"
                  >
                    {t("arbitrageConfirm")}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}
