"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CalendarPlus,
  Check,
  QrCode,
  Search,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { QrCodeModal } from "@/components/qr/qr-code-modal";
import { useWorkspace } from "@/components/shell/workspace-context";
import {
  ApiError,
  decideReservationApi,
  getApiBaseUrl,
  listReservationsApi,
  verifyReservationQrApi,
  type ReservationOut,
  type ReservationStatus,
  type ReservationUsageType,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  formatAlgiersDate,
  formatReservationStatus,
  formatUsageType,
} from "@/lib/formatters";
import { useI18n } from "@/lib/i18n";

type ReservationTab = "validate" | "mine" | "scope";

function formatFrenchSlot(startIso: string, endIso: string): string {
  const start = new Date(startIso);
  const end = new Date(endIso);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) {
    return `${startIso.slice(0, 16).replace("T", " ")} → ${endIso.slice(11, 16)}`;
  }
  const dayLabel = new Intl.DateTimeFormat("fr-FR", {
    weekday: "short",
    day: "2-digit",
    month: "short",
    timeZone: "Africa/Algiers",
  }).format(start);
  const cleanDay = dayLabel.replace(".", "");
  const capDay = cleanDay.charAt(0).toUpperCase() + cleanDay.slice(1);
  const startClock = new Intl.DateTimeFormat("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Africa/Algiers",
  }).format(start);
  const endClock = new Intl.DateTimeFormat("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Africa/Algiers",
  }).format(end);
  return `${capDay} • ${startClock}–${endClock}`;
}

function formatShortDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10);
  return new Intl.DateTimeFormat("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Africa/Algiers",
  }).format(d);
}

function usageBadgeClass(usage: ReservationUsageType): string {
  switch (usage) {
    case "cours_regulier":
      return "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]";
    case "examen":
      return "bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]";
    case "evenement":
    case "manifestation":
      return "bg-[var(--ubma-blue-soft)] text-[var(--ubma-blue)]";
    case "soutenance":
      return "bg-purple-100 text-purple-700";
    case "reunion":
      return "bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]";
    default:
      return "bg-slate-100 text-slate-700";
  }
}

function statusPillClass(status: ReservationStatus): string {
  switch (status) {
    case "confirmee":
      return "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]";
    case "refusee":
      return "bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]";
    case "annulee":
      return "bg-slate-100 text-slate-600";
    case "en_arbitrage":
      return "bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]";
    default:
      return "bg-[var(--ubma-blue-soft)] text-[var(--ubma-blue)]";
  }
}

export default function ReservationsPage() {
  const { user } = useAuth();
  const { t, locale } = useI18n();
  const { openBookingDrawer, openCopilot, cachedRooms, bookingVersion } =
    useWorkspace();

  const [tab, setTab] = useState<ReservationTab>("validate");
  const [tabInitialized, setTabInitialized] = useState(false);
  const [statusFilter, setStatusFilter] = useState<"all" | ReservationStatus>(
    "all",
  );
  const [searchQuery, setSearchQuery] = useState("");
  const [blocFilter, setBlocFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [allReservations, setAllReservations] = useState<ReservationOut[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [nowMs, setNowMs] = useState<number>(0);

  const [cancelConfirmId, setCancelConfirmId] = useState<string | null>(null);
  const [refuseTargetId, setRefuseTargetId] = useState<string | null>(null);
  const [refuseReason, setRefuseReason] = useState("");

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
  const canValidateRole =
    user?.role === "ADMIN" ||
    user?.role === "N1" ||
    user?.role === "N2" ||
    user?.role === "N3" ||
    (user?.role === "A3" && !isMaintenanceSubRole);

  useEffect(() => {
    setNowMs(Date.now());
  }, [allReservations]);

  useEffect(() => {
    if (!user || tabInitialized) return;
    setTab(canValidateRole ? "validate" : "mine");
    setTabInitialized(true);
  }, [user, canValidateRole, tabInitialized]);

  const loadData = useCallback(async () => {
    try {
      const list = await listReservationsApi();
      setAllReservations(list);
      if (!canValidateRole) {
        setTab("mine");
      }
    } catch {
      return;
    }
  }, [canValidateRole]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadData();
    });
  }, [loadData, bookingVersion]);

  const roomMetaById = useMemo(() => {
    const map = new Map<
      string,
      {
        code: string;
        name: string;
        bloc: string;
        capacity: number;
        examCapacity: number;
        diplomas: string[];
      }
    >();
    for (const r of cachedRooms) {
      const bloc = r.code.startsWith("H") || r.code === "Amphi 01"
        ? "Bloc H"
        : r.code.startsWith("J") || r.code === "Amphi 02"
          ? "Bloc J"
          : r.code.startsWith("K")
            ? "Bloc K"
            : r.code.startsWith("RECT")
              ? "Rectorat"
              : "";
      map.set(r.id, {
        code: r.code,
        name: r.name,
        bloc,
        capacity: r.max_capacity,
        examCapacity:
          r.exam_capacity ?? Math.max(1, Math.floor(r.max_capacity / 2)),
        diplomas: r.diploma_programs ?? [],
      });
    }
    return map;
  }, [cachedRooms]);

  const myReservations = useMemo(
    () =>
      allReservations.filter((res) =>
        user ? res.requester_id === user.id : false,
      ),
    [allReservations, user],
  );

  const pendingValidations = useMemo(
    () =>
      canValidateRole
        ? allReservations.filter(
            (res) => res.status === "demandee" && Boolean(res.can_validate),
          )
        : [],
    [allReservations, canValidateRole],
  );

  const tabBaseReservations = useMemo(() => {
    if (tab === "validate" && canValidateRole) return pendingValidations;
    if (tab === "scope" && canValidateRole) return allReservations;
    return myReservations;
  }, [
    tab,
    canValidateRole,
    pendingValidations,
    allReservations,
    myReservations,
  ]);

  const searchFilteredTab = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return tabBaseReservations.filter((res) => {
      const cached = roomMetaById.get(res.room_id);
      const blocRaw = res.bloc_name ?? cached?.bloc ?? "";
      if (blocFilter && blocRaw !== blocFilter) return false;
      const resDate = formatAlgiersDate(res.start_time);
      if (dateFrom && resDate < dateFrom) return false;
      if (dateTo && resDate > dateTo) return false;
      if (!q) return true;
      const code = (res.room_code ?? cached?.code ?? "").toLowerCase();
      const name = (res.room_name ?? cached?.name ?? "").toLowerCase();
      const bloc = blocRaw.toLowerCase();
      const diplomas = (cached?.diplomas ?? []).join(" ").toLowerCase();
      const reqRole = (res.requester_role ?? "").toLowerCase();
      return (
        res.motif.toLowerCase().includes(q) ||
        code.includes(q) ||
        name.includes(q) ||
        bloc.includes(q) ||
        diplomas.includes(q) ||
        reqRole.includes(q)
      );
    });
  }, [
    tabBaseReservations,
    searchQuery,
    blocFilter,
    dateFrom,
    dateTo,
    roomMetaById,
  ]);

  const statusCounts = useMemo(() => {
    const counts: Record<"all" | ReservationStatus, number> = {
      all: searchFilteredTab.length,
      demandee: 0,
      confirmee: 0,
      refusee: 0,
      annulee: 0,
      en_arbitrage: 0,
      terminee: 0,
    };
    for (const r of searchFilteredTab) {
      counts[r.status] = (counts[r.status] ?? 0) + 1;
    }
    return counts;
  }, [searchFilteredTab]);

  const visibleReservations = useMemo(() => {
    if (statusFilter === "all") return searchFilteredTab;
    return searchFilteredTab.filter((res) => res.status === statusFilter);
  }, [searchFilteredTab, statusFilter]);

  async function handleDecision(
    id: string,
    action: "confirm" | "refuse" | "cancel",
    reason?: string,
  ) {
    setBusyId(id);
    setErrorMsg(null);
    try {
      await decideReservationApi(id, {
        action,
        reason,
      });
      setCancelConfirmId(null);
      setRefuseTargetId(null);
      setRefuseReason("");
      await loadData();
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMsg(
          err.ruleCode ? `[${err.ruleCode}] ${err.message}` : err.message,
        );
      } else {
        setErrorMsg("Action impossible.");
      }
    } finally {
      setBusyId(null);
    }
  }

  async function handleOpenPassQr(res: ReservationOut) {
    const verifyUrl = `${getApiBaseUrl()}/reservations/verify-qr/${res.qr_access_token}`;
    const cached = roomMetaById.get(res.room_id);
    const roomCode = res.room_code ?? cached?.code ?? res.room_id.slice(0, 8);
    try {
      const verified = await verifyReservationQrApi(res.qr_access_token);
      setActiveQrPass({
        title: res.motif,
        codeLabel: verified.room.code,
        subtitle: `${verified.window_state.toUpperCase()} · ${formatReservationStatus(verified.status, locale)} · ${formatFrenchSlot(res.start_time, res.end_time)}`,
        qrValue: verifyUrl,
      });
    } catch {
      setActiveQrPass({
        title: res.motif,
        codeLabel: roomCode,
        subtitle: formatFrenchSlot(res.start_time, res.end_time),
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
              RG-09 : Votre profil ({user?.role ?? "—"}) est en consultation
              uniquement et ne peut pas réserver de salle.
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
        {canValidateRole ? (
          <button
            type="button"
            onClick={() => {
              setTab("validate");
              setStatusFilter("all");
            }}
            className={`lg-chip min-h-[38px] rounded-xl px-4 text-xs font-semibold ${
              tab === "validate"
                ? "border-[var(--ubma-gold)] bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]"
                : "text-[var(--text-secondary)]"
            }`}
          >
            À valider ({pendingValidations.length})
          </button>
        ) : null}

        <button
          type="button"
          onClick={() => {
            setTab("mine");
            setStatusFilter("all");
          }}
          className={`lg-chip min-h-[38px] rounded-xl px-4 text-xs font-semibold ${
            tab === "mine"
              ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
              : "text-[var(--text-secondary)]"
          }`}
        >
          Mes réservations ({myReservations.length})
        </button>

        {canValidateRole ? (
          <button
            type="button"
            onClick={() => {
              setTab("scope");
              setStatusFilter("all");
            }}
            className={`lg-chip min-h-[38px] rounded-xl px-4 text-xs font-semibold ${
              tab === "scope"
                ? "border-[var(--ubma-blue)] bg-[var(--ubma-blue-soft)] text-[var(--ubma-blue)]"
                : "text-[var(--text-secondary)]"
            }`}
          >
            Toutes (périmètre) ({allReservations.length})
          </button>
        ) : null}
      </div>

      <div className="space-y-3">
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

        <div className="lg-panel flex flex-wrap items-center gap-2.5 rounded-2xl p-3">
          <div className="relative min-w-[200px] flex-1">
            <Search className="pointer-events-none absolute top-1/2 start-3 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Salle (H01, Amphi 01), motif, rôle..."
              className="min-h-[38px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-white ps-8 pe-3 text-xs text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
            />
          </div>

          <select
            value={blocFilter}
            onChange={(e) => setBlocFilter(e.target.value)}
            aria-label="Filtrer par bloc"
            className="min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-white px-3 text-xs text-[var(--text-primary)]"
          >
            <option value="">Tous les blocs</option>
            <option value="Bloc H">Bloc H</option>
            <option value="Bloc J">Bloc J</option>
            <option value="Bloc K">Bloc K</option>
            <option value="Rectorat">Rectorat</option>
          </select>

          <div className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
            <span className="font-medium">Du</span>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              aria-label="Date de début"
              className="tabular-nums min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-white px-2.5 text-xs text-[var(--text-primary)]"
            />
            <span className="font-medium">Au</span>
            <input
              type="date"
              value={dateTo}
              min={dateFrom || undefined}
              onChange={(e) => setDateTo(e.target.value)}
              aria-label="Date de fin"
              className="tabular-nums min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-white px-2.5 text-xs text-[var(--text-primary)]"
            />
          </div>

          {searchQuery ||
          blocFilter ||
          dateFrom ||
          dateTo ||
          statusFilter !== "all" ? (
            <button
              type="button"
              onClick={() => {
                setSearchQuery("");
                setBlocFilter("");
                setDateFrom("");
                setDateTo("");
                setStatusFilter("all");
              }}
              className="min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] px-3 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              Réinitialiser
            </button>
          ) : null}
        </div>
      </div>

      {errorMsg ? (
        <div
          role="alert"
          className="rounded-xl bg-[var(--ubma-crimson-soft)] px-4 py-2.5 text-xs font-medium text-[var(--ubma-crimson)]"
        >
          {errorMsg}
        </div>
      ) : null}

      {visibleReservations.length === 0 ? (
        <div className="lg-panel rounded-2xl p-10 text-center text-sm text-[var(--text-muted)]">
          {t("calendarNoEvents")}
        </div>
      ) : (
        <div className="lg-panel divide-y divide-[var(--glass-border-subtle)] overflow-hidden rounded-2xl">
          {visibleReservations.map((res) => {
            const cached = roomMetaById.get(res.room_id);
            const roomCode =
              res.room_code ?? cached?.code ?? res.room_id.slice(0, 8);
            const roomName = res.room_name ?? cached?.name ?? "";
            const blocName = res.bloc_name ?? cached?.bloc ?? "";
            const cap =
              res.usage_type === "examen"
                ? (res.room_exam_capacity ?? cached?.examCapacity)
                : (res.room_capacity ?? cached?.capacity);

            const startMs = new Date(res.start_time).getTime();
            const isFuture = nowMs > 0 && startMs > nowMs;
            const isRequester = Boolean(user && res.requester_id === user.id);
            const isAdmin = user?.role === "ADMIN";

            const showQrPass = res.status === "confirmee";
            const showCancel =
              (res.status === "demandee" ||
                res.status === "confirmee" ||
                res.status === "en_arbitrage") &&
              isFuture &&
              (isRequester || Boolean(res.can_validate) || isAdmin);
            const showDecision =
              res.status === "demandee" && Boolean(res.can_validate);

            const step3Done =
              res.status === "confirmee" ||
              res.status === "refusee" ||
              res.status === "annulee";

            return (
              <article
                key={res.id}
                className="flex flex-col gap-3 px-4 py-4 lg:flex-row lg:items-center lg:justify-between"
              >
                <div className="min-w-0 flex-1 space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold text-[var(--ubma-blue)]">
                      {roomCode}
                      {roomName ? ` · ${roomName}` : ""}
                    </span>
                    {blocName ? (
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                        {blocName}
                      </span>
                    ) : null}
                    <span
                      className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${usageBadgeClass(res.usage_type)}`}
                    >
                      {formatUsageType(res.usage_type, locale)}
                    </span>
                    <span
                      className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${statusPillClass(res.status)}`}
                    >
                      {formatReservationStatus(res.status, locale)}
                    </span>
                    {res.requester_role ? (
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[10px] font-semibold text-slate-600">
                        {res.requester_role}
                      </span>
                    ) : null}
                  </div>

                  <p className="text-sm font-semibold text-[var(--text-primary)]">
                    {res.motif}
                  </p>

                  <div className="flex flex-wrap items-center gap-3 text-xs text-[var(--text-secondary)]">
                    <span className="tabular-nums font-medium text-[var(--text-primary)]">
                      {formatFrenchSlot(res.start_time, res.end_time)}
                    </span>
                    <span className="inline-flex items-center gap-1 tabular-nums font-mono">
                      <Users className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                      {res.headcount}
                      {cap ? ` / ${cap}` : ""} pl.
                    </span>
                    {res.rejection_reason ? (
                      <span className="text-[11px] text-[var(--ubma-crimson)]">
                        Motif : {res.rejection_reason}
                      </span>
                    ) : null}
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 pt-1 font-mono text-[10px]">
                    <span className="rounded bg-[var(--ubma-emerald-soft)] px-2 py-0.5 text-[var(--ubma-emerald)]">
                      1. Demandée ({formatShortDate(res.created_at)})
                    </span>
                    <span className="text-slate-300">→</span>
                    <span className="rounded bg-[var(--ubma-emerald-soft)] px-2 py-0.5 text-[var(--ubma-emerald)]">
                      2. Contrôles RG
                    </span>
                    <span className="text-slate-300">→</span>
                    <span
                      className={`rounded px-2 py-0.5 ${
                        res.status === "en_arbitrage"
                          ? "bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]"
                          : step3Done
                            ? "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                            : "bg-[var(--ubma-blue-soft)] text-[var(--ubma-blue)]"
                      }`}
                    >
                      3.{" "}
                      {res.status === "en_arbitrage"
                        ? "Arbitrage"
                        : "Validation"}{" "}
                      ({formatShortDate(res.updated_at)})
                    </span>
                    <span className="text-slate-300">→</span>
                    <span
                      className={`rounded px-2 py-0.5 ${statusPillClass(res.status)}`}
                    >
                      4. {formatReservationStatus(res.status, locale)}
                    </span>
                  </div>
                </div>

                <div className="flex flex-col items-start gap-2 lg:items-end">
                  <div className="flex flex-wrap items-center gap-2">
                    {showQrPass ? (
                      <button
                        type="button"
                        onClick={() => void handleOpenPassQr(res)}
                        title={t("bookingQrPass")}
                        aria-label={t("bookingQrPass")}
                        className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)] transition hover:opacity-90"
                      >
                        <QrCode className="h-4 w-4" />
                      </button>
                    ) : null}

                    {showDecision ? (
                      <>
                        <button
                          type="button"
                          disabled={busyId === res.id}
                          onClick={() => {
                            setRefuseTargetId(
                              refuseTargetId === res.id ? null : res.id,
                            );
                            setRefuseReason("");
                            setCancelConfirmId(null);
                          }}
                          className="inline-flex min-h-[36px] items-center gap-1 rounded-xl border border-[var(--glass-border-subtle)] px-3 text-xs font-semibold text-[var(--ubma-crimson)] disabled:opacity-50"
                        >
                          <X className="h-3.5 w-3.5" />
                          <span>{t("arbitrageRefuse")}</span>
                        </button>
                        <button
                          type="button"
                          disabled={busyId === res.id}
                          onClick={() => void handleDecision(res.id, "confirm")}
                          className="inline-flex min-h-[36px] items-center gap-1 rounded-xl bg-[var(--ubma-emerald-strong)] px-3 text-xs font-semibold text-white disabled:opacity-50"
                        >
                          <Check className="h-3.5 w-3.5" />
                          <span>{t("arbitrageConfirm")}</span>
                        </button>
                      </>
                    ) : null}

                    {showCancel ? (
                      cancelConfirmId === res.id ? (
                        <div className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--ubma-crimson)]/40 bg-[var(--ubma-crimson-soft)] px-2.5 py-1 text-xs">
                          <span className="font-medium text-[var(--ubma-crimson)]">
                            Annuler ?
                          </span>
                          <button
                            type="button"
                            disabled={busyId === res.id}
                            onClick={() =>
                              void handleDecision(res.id, "cancel")
                            }
                            className="rounded-lg bg-[var(--ubma-crimson)] px-2 py-1 text-[11px] font-semibold text-white"
                          >
                            Confirmer
                          </button>
                          <button
                            type="button"
                            onClick={() => setCancelConfirmId(null)}
                            className="rounded-lg px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)]"
                          >
                            Non
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          disabled={busyId === res.id}
                          onClick={() => {
                            setCancelConfirmId(res.id);
                            setRefuseTargetId(null);
                          }}
                          className="min-h-[36px] rounded-xl border border-[var(--glass-border-subtle)] px-3 text-xs font-semibold text-[var(--ubma-crimson)] disabled:opacity-50"
                        >
                          {t("cancelBooking")}
                        </button>
                      )
                    ) : null}
                  </div>

                  {refuseTargetId === res.id ? (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (refuseReason.trim().length < 3) return;
                        void handleDecision(
                          res.id,
                          "refuse",
                          refuseReason.trim(),
                        );
                      }}
                      className="flex w-full max-w-sm items-center gap-2 rounded-xl border border-[var(--ubma-crimson)]/40 bg-[var(--ubma-crimson-soft)]/50 p-2"
                    >
                      <input
                        type="text"
                        required
                        minLength={3}
                        value={refuseReason}
                        onChange={(e) => setRefuseReason(e.target.value)}
                        placeholder="Motif du refus (obligatoire)..."
                        className="min-h-[34px] flex-1 rounded-lg border border-[var(--glass-border-subtle)] bg-white px-2.5 text-xs text-[var(--text-primary)] outline-none"
                      />
                      <button
                        type="submit"
                        disabled={
                          busyId === res.id || refuseReason.trim().length < 3
                        }
                        className="min-h-[34px] rounded-lg bg-[var(--ubma-crimson)] px-3 text-xs font-semibold text-white disabled:opacity-50"
                      >
                        Refuser
                      </button>
                    </form>
                  ) : null}
                </div>
              </article>
            );
          })}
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
