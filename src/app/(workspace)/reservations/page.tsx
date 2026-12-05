"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { CalendarPlus, Check, QrCode, Search, Sparkles, X } from "lucide-react";
import { QrCodeModal } from "@/components/qr/qr-code-modal";
import { useWorkspace } from "@/components/shell/workspace-context";
import {
  ApiError,
  decideReservationApi,
  declareReservationUsageApi,
  getApiBaseUrl,
  listReservationsApi,
  verifyReservationQrApi,
  type ReservationOut,
  type ReservationStatus,
} from "@/lib/api";
import { isGovernanceRole, useAuth } from "@/lib/auth";
import { formatReservationStatus, formatUsageType } from "@/lib/formatters";
import { useI18n } from "@/lib/i18n";

export default function ReservationsPage() {
  const { user } = useAuth();
  const { t, locale } = useI18n();
  const { openBookingDrawer, openCopilot, cachedRooms, bookingVersion } = useWorkspace();

  const [tab, setTab] = useState<"mine" | "validate">("mine");
  const [statusFilter, setStatusFilter] = useState<"all" | ReservationStatus>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [allReservations, setAllReservations] = useState<ReservationOut[]>([]);
  const [pendingQueue, setPendingQueue] = useState<ReservationOut[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [activeQrPass, setActiveQrPass] = useState<{
    title: string;
    codeLabel: string;
    subtitle: string;
    qrValue: string;
  } | null>(null);

  const isMaintenanceSubRole =
    user?.role === "A3" &&
    (user?.sub_role === "responsable_maintenance" ||
      user?.sub_role === "agent_maintenance");
  const canReserve = user?.role !== "A1" && !isMaintenanceSubRole;
  const canValidate =
    user?.role === "ADMIN" ||
    user?.role === "N1" ||
    user?.role === "N2" ||
    user?.role === "N3" ||
    (user?.role === "A3" && !isMaintenanceSubRole);

  const roomById = useMemo(() => {
    const map = new Map<string, string>();
    for (const r of cachedRooms) {
      map.set(r.id, `${r.code} · ${r.name}`);
    }
    return map;
  }, [cachedRooms]);

  const roomCodeOnlyById = useMemo(() => {
    const map = new Map<string, string>();
    for (const r of cachedRooms) {
      map.set(r.id, r.code);
    }
    return map;
  }, [cachedRooms]);

  const loadData = useCallback(async () => {
    try {
      const mine = await listReservationsApi();
      setAllReservations(mine);
      if (canValidate) {
        const pending = await listReservationsApi("demandee");
        setPendingQueue(pending);
      } else {
        setPendingQueue([]);
        setTab("mine");
      }
    } catch {
      return;
    }
  }, [canValidate]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadData();
    });
  }, [loadData, bookingVersion]);

  const roomMetaById = useMemo(() => {
    const map = new Map<string, { code: string; name: string; diplomas: string[] }>();
    for (const r of cachedRooms) {
      map.set(r.id, {
        code: r.code,
        name: r.name,
        diplomas: r.diploma_programs ?? [],
      });
    }
    return map;
  }, [cachedRooms]);

  const myReservations = useMemo(
    () =>
      allReservations.filter((res) =>
        user ? res.requester_id === user.id : true,
      ),
    [allReservations, user],
  );

  const searchFilteredMine = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return myReservations;
    return myReservations.filter((res) => {
      const rm = roomMetaById.get(res.room_id);
      const haystack = [
        res.motif,
        rm?.code ?? "",
        rm?.name ?? "",
        ...(rm?.diplomas ?? []),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [myReservations, roomMetaById, searchQuery]);

  const statusCounts = useMemo(() => {
    const counts: Record<"all" | ReservationStatus, number> = {
      all: searchFilteredMine.length,
      confirmee: 0,
      demandee: 0,
      en_arbitrage: 0,
      refusee: 0,
      annulee: 0,
      terminee: 0,
    };
    for (const res of searchFilteredMine) {
      counts[res.status] = (counts[res.status] ?? 0) + 1;
    }
    return counts;
  }, [searchFilteredMine]);

  const visibleMyReservations = useMemo(
    () =>
      statusFilter === "all"
        ? searchFilteredMine
        : searchFilteredMine.filter((res) => res.status === statusFilter),
    [searchFilteredMine, statusFilter],
  );

  async function handleDecision(
    id: string,
    action: "confirm" | "refuse" | "cancel",
  ) {
    setBusyId(id);
    setErrorMsg(null);
    try {
      await decideReservationApi(id, {
        action,
        reason: action === "refuse" ? "Refus gouvernance" : undefined,
      });
      await loadData();
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.message : "Erreur action réservation.",
      );
    } finally {
      setBusyId(null);
    }
  }

  async function handleOpenPassQr(res: ReservationOut) {
    const verifyUrl = `${getApiBaseUrl()}/reservations/verify-qr/${res.qr_access_token}`;
    const roomCode = roomCodeOnlyById.get(res.room_id) ?? res.room_id.slice(0, 8);
    try {
      const verified = await verifyReservationQrApi(res.qr_access_token);
      setActiveQrPass({
        title: res.motif,
        codeLabel: verified.room.code,
        subtitle: `${verified.window_state.toUpperCase()} · ${formatReservationStatus(verified.status, locale)} · ${res.start_time.slice(0, 16).replace("T", " ")}`,
        qrValue: verifyUrl,
      });
    } catch {
      setActiveQrPass({
        title: res.motif,
        codeLabel: roomCode,
        subtitle: `${res.start_time.slice(0, 16).replace("T", " ")} → ${res.end_time.slice(11, 16)}`,
        qrValue: verifyUrl,
      });
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl font-bold tracking-tight text-[var(--text-primary)]">
            {t("navReservations")}
          </h1>
          <p className="text-xs text-[var(--text-secondary)]">
            {t("bookingTitle")} · {t("bookingQrPass")}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={openCopilot}
            className="lg-chip inline-flex min-h-[42px] items-center gap-2 rounded-xl px-3.5 text-xs font-semibold text-[var(--ubma-emerald)] transition hover:border-[var(--ubma-emerald)]"
          >
            <Sparkles className="h-4 w-4" />
            <span>Recherche IA</span>
          </button>

          {!canReserve ? (
            <div className="rounded-xl border border-[var(--ubma-amber)] bg-[var(--ubma-amber-soft)] px-3.5 py-2 text-xs font-semibold text-[var(--ubma-amber)]">
              RG-09 : Votre profil n&apos;est pas autorisé à réserver une salle.
            </div>
          ) : (
            <button
              type="button"
              onClick={() => openBookingDrawer(null)}
              className="inline-flex min-h-[42px] items-center gap-2 rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-xs font-semibold text-white transition hover:opacity-95"
            >
              <CalendarPlus className="h-4 w-4" />
              <span>{t("newReservation")}</span>
            </button>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setTab("mine")}
          className={`lg-chip min-h-[38px] rounded-xl px-4 text-xs font-semibold ${
            tab === "mine"
              ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
              : "text-[var(--text-secondary)]"
          }`}
        >
          {t("myReservations")} ({myReservations.length})
        </button>

        {canValidate ? (
          <button
            type="button"
            onClick={() => setTab("validate")}
            className={`lg-chip min-h-[38px] rounded-xl px-4 text-xs font-semibold ${
              tab === "validate"
                ? "border-[var(--ubma-gold)] bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]"
                : "text-[var(--text-secondary)]"
            }`}
          >
            {t("toValidate")} ({pendingQueue.length})
          </button>
        ) : null}
      </div>

      {tab === "mine" ? (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-1.5">
            {(
              [
                { key: "all", label: "Toutes" },
                { key: "confirmee", label: "Confirmée" },
                { key: "demandee", label: "En attente" },
                { key: "en_arbitrage", label: "En arbitrage" },
                { key: "refusee", label: "Refusée" },
                { key: "annulee", label: "Annulée" },
              ] as const
            ).map((pill) => (
              <button
                key={pill.key}
                type="button"
                onClick={() => setStatusFilter(pill.key)}
                className={`lg-chip tabular-nums min-h-[34px] rounded-lg px-3 text-xs font-medium transition ${
                  statusFilter === pill.key
                    ? "border-[var(--ubma-blue)] bg-[var(--ubma-blue-soft)] font-semibold text-[var(--ubma-blue)]"
                    : "text-[var(--text-secondary)]"
                }`}
              >
                {pill.label} ({statusCounts[pill.key]})
              </button>
            ))}
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute top-1/2 start-3 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Module, salle, diplôme…"
              className="min-h-[38px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] ps-8 pe-3 text-xs text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
            />
          </div>
        </div>
      ) : null}

      {errorMsg ? (
        <div
          role="alert"
          className="rounded-xl bg-[var(--ubma-crimson-soft)] px-4 py-2.5 text-xs font-medium text-[var(--ubma-crimson)]"
        >
          {errorMsg}
        </div>
      ) : null}

      {tab === "mine" ? (
        visibleMyReservations.length === 0 ? (
          <div className="lg-panel rounded-2xl p-10 text-center text-sm text-[var(--text-muted)]">
            {t("calendarNoEvents")}
          </div>
        ) : (
          <div className="lg-panel divide-y divide-[var(--glass-border-subtle)] overflow-hidden rounded-2xl">
            {visibleMyReservations.map((res) => (
              <article
                key={res.id}
                className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold text-[var(--ubma-blue)]">
                      {roomById.get(res.room_id) ?? res.room_id.slice(0, 8)}
                    </span>
                    <span className="rounded-md bg-[var(--glass-chip-fill)] px-2 py-0.5 text-[11px] font-semibold text-[var(--text-primary)]">
                      {formatReservationStatus(res.status, locale)}
                    </span>
                  </div>
                  <p className="text-sm font-semibold text-[var(--text-primary)]">
                    {res.motif}
                  </p>
                  <p className="tabular-nums font-mono text-xs text-[var(--text-secondary)]">
                    {res.start_time.slice(0, 16).replace("T", " ")} →{" "}
                    {res.end_time.slice(11, 16)} · {res.headcount}{" "}
                    {t("capacityLabel")} · {formatUsageType(res.usage_type, locale)}
                  </p>
                  <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[10px] font-mono">
                    <span className="rounded bg-[var(--ubma-emerald-soft)] px-1.5 py-0.5 text-[var(--ubma-emerald)]">
                      1. Demandée ({res.created_at.slice(0, 10)})
                    </span>
                    <span className="rounded bg-[var(--ubma-emerald-soft)] px-1.5 py-0.5 text-[var(--ubma-emerald)]">
                      2. Contrôles RG
                    </span>
                    <span
                      className={`rounded px-1.5 py-0.5 ${
                        res.status === "confirmee"
                          ? "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                          : res.status === "refusee"
                            ? "bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]"
                            : "bg-[var(--ubma-amber-soft)] text-[var(--ubma-amber)]"
                      }`}
                    >
                      3. {formatReservationStatus(res.status, locale)}
                    </span>
                    <span
                      className={`rounded px-1.5 py-0.5 ${
                        res.usage_status === "oui"
                          ? "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                          : res.usage_status === "non"
                            ? "bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]"
                            : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      4. Usage: {res.usage_status ?? "inconnu"}
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {res.status === "confirmee" ? (
                    <div className="inline-flex rounded-xl border border-[var(--glass-border-subtle)] p-0.5 text-[11px]">
                      <button
                        type="button"
                        disabled={busyId === res.id}
                        onClick={async () => {
                          setBusyId(res.id);
                          try {
                            await declareReservationUsageApi(res.id, {
                              usage_status: "oui",
                            });
                            await loadData();
                          } finally {
                            setBusyId(null);
                          }
                        }}
                        className={`rounded-lg px-2 py-1 font-semibold ${
                          res.usage_status === "oui"
                            ? "bg-[var(--ubma-emerald)] text-white"
                            : "text-[var(--text-secondary)]"
                        }`}
                      >
                        Utilisée
                      </button>
                      <button
                        type="button"
                        disabled={busyId === res.id}
                        onClick={async () => {
                          setBusyId(res.id);
                          try {
                            await declareReservationUsageApi(res.id, {
                              usage_status: "non",
                            });
                            await loadData();
                          } finally {
                            setBusyId(null);
                          }
                        }}
                        className={`rounded-lg px-2 py-1 font-semibold ${
                          res.usage_status === "non"
                            ? "bg-[var(--ubma-crimson)] text-white"
                            : "text-[var(--text-secondary)]"
                        }`}
                      >
                        Non utilisée
                      </button>
                    </div>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => void handleOpenPassQr(res)}
                    className="inline-flex min-h-[36px] items-center gap-1.5 rounded-xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] px-3 font-mono text-xs font-semibold text-[var(--ubma-emerald)]"
                  >
                    <QrCode className="h-3.5 w-3.5" />
                    <span>{t("bookingQrPass")}</span>
                  </button>

                  {res.status === "demandee" || res.status === "confirmee" ? (
                    <button
                      type="button"
                      disabled={busyId === res.id}
                      onClick={() => void handleDecision(res.id, "cancel")}
                      className="min-h-[36px] rounded-xl border border-[var(--glass-border-subtle)] px-3 text-xs font-semibold text-[var(--ubma-crimson)] disabled:opacity-50"
                    >
                      {t("cancelBooking")}
                    </button>
                  ) : null}
                </div>
              </article>
            ))}
          </div>
        )
      ) : pendingQueue.length === 0 ? (
        <div className="lg-panel rounded-2xl p-10 text-center text-sm text-[var(--text-muted)]">
          {t("calendarNoEvents")}
        </div>
      ) : (
        <div className="lg-panel divide-y divide-[var(--glass-border-subtle)] overflow-hidden rounded-2xl">
          {pendingQueue.map((res) => (
            <article
              key={res.id}
              className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5"
            >
              <div className="min-w-0 space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold text-[var(--ubma-blue)]">
                    {roomById.get(res.room_id) ?? res.room_id.slice(0, 8)}
                  </span>
                  <span className="rounded-lg bg-[var(--ubma-gold-soft)] px-2 py-0.5 text-[11px] font-semibold text-[var(--ubma-gold)]">
                    {formatUsageType(res.usage_type, locale)}
                  </span>
                </div>
                <p className="text-sm font-semibold text-[var(--text-primary)]">
                  {res.motif}
                </p>
                <p className="tabular-nums font-mono text-xs text-[var(--text-secondary)]">
                  {res.start_time.slice(0, 16).replace("T", " ")} →{" "}
                  {res.end_time.slice(11, 16)} · {res.headcount}{" "}
                  {t("capacityLabel")}
                </p>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={busyId === res.id}
                  onClick={() => void handleDecision(res.id, "refuse")}
                  className="inline-flex min-h-[36px] items-center gap-1 rounded-xl border border-[var(--glass-border-subtle)] px-3 text-xs font-semibold text-[var(--ubma-crimson)]"
                >
                  <X className="h-3.5 w-3.5" />
                  <span>{t("arbitrageRefuse")}</span>
                </button>
                <button
                  type="button"
                  disabled={busyId === res.id}
                  onClick={() => void handleDecision(res.id, "confirm")}
                  className="inline-flex min-h-[36px] items-center gap-1 rounded-xl bg-[var(--ubma-emerald-strong)] px-3 text-xs font-semibold text-white"
                >
                  <Check className="h-3.5 w-3.5" />
                  <span>{t("arbitrageConfirm")}</span>
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      <QrCodeModal
        open={Boolean(activeQrPass)}
        title={activeQrPass?.title ?? ""}
        codeLabel={activeQrPass?.codeLabel ?? ""}
        subtitle={activeQrPass?.subtitle}
        qrValue={activeQrPass?.qrValue ?? ""}
        downloadLabel={t("qrDownloadPng")}
        printLabel={t("qrPrintPoster")}
        onClose={() => setActiveQrPass(null)}
      />
    </div>
  );
}
