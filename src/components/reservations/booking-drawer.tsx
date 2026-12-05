"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  Info,
  QrCode,
  Repeat,
  ShieldAlert,
  Wrench,
  X,
} from "lucide-react";
import { QrCodeModal } from "@/components/qr/qr-code-modal";
import {
  ApiError,
  createRecurringReservationApi,
  createReservationApi,
  getApiBaseUrl,
  type AlternativeSlotOut,
  type EquipmentKey,
  type RecurringReservationOutcome,
  type ReservationCreateOutcome,
  type ReservationUsageType,
  type RoomOut,
} from "@/lib/api";
import { isGovernanceRole, useAuth } from "@/lib/auth";
import {
  formatAlgiersClock,
  formatAlgiersDate,
  formatAlgiersSlot,
  formatSpaceType,
  formatUsageType,
} from "@/lib/formatters";
import { useI18n } from "@/lib/i18n";

export interface BookingPrefill {
  roomId?: string;
  roomCode?: string;
  roomName?: string;
  maxCapacity?: number;
  startTime?: string;
  endTime?: string;
  headcount?: number;
  usageType?: ReservationUsageType;
  requiredEquipment?: Record<string, boolean>;
  motif?: string;
}

interface BookingDrawerProps {
  open: boolean;
  prefill: BookingPrefill | null;
  rooms: RoomOut[];
  onClose: () => void;
  onSuccess?: () => void;
}

const EQUIPMENT_KEYS: EquipmentKey[] = ["vp", "tbi", "clim", "pmr", "reseau"];

const USAGE_OPTIONS: ReservationUsageType[] = [
  "cours_regulier",
  "examen",
  "evenement",
  "reunion",
  "usage_libre",
];

function nextValidAcademicDateStr(): string {
  const candidate = new Date(Date.now() + 36 * 3600_000);
  for (let i = 0; i < 7; i += 1) {
    const day = candidate.getDay();
    if (day !== 5 && day !== 6) {
      return candidate.toISOString().slice(0, 10);
    }
    candidate.setDate(candidate.getDate() + 1);
  }
  return candidate.toISOString().slice(0, 10);
}

function toLocalDateInput(iso?: string): string {
  if (iso && iso.length >= 10) return formatAlgiersDate(iso);
  return nextValidAcademicDateStr();
}

function addDaysToDateStr(baseDateStr: string, days: number): string {
  const parsed = new Date(`${baseDateStr}T12:00:00Z`);
  if (Number.isNaN(parsed.getTime())) {
    return nextValidAcademicDateStr();
  }
  parsed.setUTCDate(parsed.getUTCDate() + days);
  return parsed.toISOString().slice(0, 10);
}

function pythonWeekdayFromDateStr(dateStr: string): number {
  const parsed = new Date(`${dateStr}T12:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return 0;
  return (parsed.getUTCDay() + 6) % 7;
}

function isWeekendFriSat(dateStr: string): boolean {
  if (!dateStr) return false;
  const parsed = new Date(`${dateStr}T12:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return false;
  const day = parsed.getUTCDay();
  return day === 5 || day === 6;
}

function toLocalTimeInput(iso?: string, fallback = "08:00"): string {
  if (!iso) return fallback;
  const formatted = formatAlgiersClock(iso);
  return formatted || fallback;
}

function normalizeClockSeconds(clock: string, fallback = "08:00"): string {
  const trimmed = clock.trim() || fallback;
  const parts = trimmed.split(":");
  const hh = (parts[0] ?? "08").padStart(2, "0");
  const mm = (parts[1] ?? "00").padStart(2, "0");
  return `${hh}:${mm}:00`;
}

function inferBlocFromCode(code: string): string {
  if (code.startsWith("H") || code === "Amphi 01") return "Bloc H";
  if (code.startsWith("J") || code === "Amphi 02") return "Bloc J";
  if (code.startsWith("K")) return "Bloc K";
  if (code.startsWith("RECT")) return "Rectorat";
  return "Campus";
}

function formatFrenchShortDate(dateStr: string): string {
  const parsed = new Date(`${dateStr}T12:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return dateStr;
  return new Intl.DateTimeFormat("fr-FR", {
    weekday: "short",
    day: "2-digit",
    month: "short",
  }).format(parsed);
}

export function BookingDrawer({
  open,
  prefill,
  rooms,
  onClose,
  onSuccess,
}: BookingDrawerProps) {
  const { user } = useAuth();
  const { t, locale } = useI18n();

  const [roomId, setRoomId] = useState("");
  const [dateStr, setDateStr] = useState("");
  const [startClock, setStartClock] = useState("08:00");
  const [endClock, setEndClock] = useState("10:00");
  const [usageType, setUsageType] = useState<ReservationUsageType>("reunion");
  const [headcount, setHeadcount] = useState(20);
  const [motif, setMotif] = useState("");
  const [equipment, setEquipment] = useState<Record<string, boolean>>({});
  const [isRecurring, setIsRecurring] = useState(false);
  const [endDateStr, setEndDateStr] = useState("");
  const [daysOfWeek, setDaysOfWeek] = useState<number[]>([]);

  const [idempotencyKey, setIdempotencyKey] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [refusal, setRefusal] = useState<{
    ruleCode: string | null;
    code: string;
    message: string;
  } | null>(null);
  const [altAppliedHint, setAltAppliedHint] = useState<string | null>(null);
  const [alternatives, setAlternatives] = useState<AlternativeSlotOut[]>([]);
  const [outcome, setOutcome] = useState<ReservationCreateOutcome | null>(null);
  const [recurringOutcome, setRecurringOutcome] =
    useState<RecurringReservationOutcome | null>(null);
  const [qrModalOpen, setQrModalOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    queueMicrotask(() => {
      const initialDate = toLocalDateInput(prefill?.startTime);
      const firstAvailable =
        rooms.find((r) => r.status === "disponible")?.id ?? rooms[0]?.id ?? "";
      const defaultRoom = prefill?.roomId || firstAvailable;
      setRoomId(defaultRoom);
      setDateStr(initialDate);
      setStartClock(toLocalTimeInput(prefill?.startTime, "08:00"));
      setEndClock(toLocalTimeInput(prefill?.endTime, "10:00"));
      setUsageType(prefill?.usageType || "reunion");
      setHeadcount(prefill?.headcount || 20);
      setMotif(prefill?.motif || "");
      setEquipment(prefill?.requiredEquipment || {});
      setIsRecurring(false);
      setEndDateStr(addDaysToDateStr(initialDate, 28));
      setDaysOfWeek([pythonWeekdayFromDateStr(initialDate)]);
      setIdempotencyKey(crypto.randomUUID());
      setRefusal(null);
      setAltAppliedHint(null);
      setAlternatives([]);
      setOutcome(null);
      setRecurringOutcome(null);
      setQrModalOpen(false);
    });
  }, [open, prefill, rooms]);

  const selectedRoom = useMemo(
    () => rooms.find((r) => r.id === roomId) ?? null,
    [rooms, roomId],
  );

  const rotateKey = () => {
    setIdempotencyKey(crypto.randomUUID());
  };

  if (!open) return null;

  const isExamMode = usageType === "examen";
  const selectedExamCap = selectedRoom
    ? (selectedRoom.exam_capacity ??
      Math.max(1, Math.floor(selectedRoom.max_capacity / 2)))
    : 0;
  const effectiveCap: number = selectedRoom
    ? isExamMode
      ? selectedExamCap
      : selectedRoom.max_capacity
    : (prefill?.maxCapacity ?? 0);
  const capacityExceeded = effectiveCap > 0 && headcount > effectiveCap;
  const weekendSelected = isWeekendFriSat(dateStr);
  const maintenanceSelected = selectedRoom?.status === "maintenance";

  async function submitBooking() {
    if (!roomId) {
      setRefusal({
        ruleCode: null,
        code: "ROOM_REQUIRED",
        message: "Veuillez sélectionner une salle.",
      });
      return;
    }

    const cleanedMotif = motif.trim();
    if (cleanedMotif.length < 2) {
      setRefusal({
        ruleCode: null,
        code: "MOTIF_REQUIRED",
        message: "Veuillez saisir un motif (au moins 2 caractères).",
      });
      return;
    }

    if (!dateStr) {
      setRefusal({
        ruleCode: null,
        code: "DATE_REQUIRED",
        message: "Veuillez sélectionner une date de début.",
      });
      return;
    }

    const normStartClock = normalizeClockSeconds(startClock, "08:00");
    const normEndClock = normalizeClockSeconds(endClock, "10:00");
    if (normEndClock <= normStartClock) {
      setRefusal({
        ruleCode: null,
        code: "INVALID_TIME_WINDOW",
        message: "L'heure de fin doit être postérieure à l'heure de début.",
      });
      return;
    }

    if (isRecurring) {
      if (!endDateStr || endDateStr < dateStr) {
        setRefusal({
          ruleCode: null,
          code: "INVALID_RECURRING_END",
          message:
            "La date de fin de récurrence doit être postérieure ou égale à la date de début.",
        });
        return;
      }
      if (daysOfWeek.length === 0) {
        setRefusal({
          ruleCode: null,
          code: "DAYS_REQUIRED",
          message: "Veuillez sélectionner au moins un jour de récurrence.",
        });
        return;
      }
    }

    const startIso = `${dateStr}T${normStartClock}+01:00`;
    const endIso = `${dateStr}T${normEndClock}+01:00`;

    setSubmitting(true);
    setRefusal(null);
    setAltAppliedHint(null);
    setAlternatives([]);
    setOutcome(null);
    setRecurringOutcome(null);

    try {
      if (isRecurring) {
        const res = await createRecurringReservationApi(
          {
            room_id: roomId,
            motif: cleanedMotif,
            usage_type: usageType,
            headcount,
            required_equipment: equipment,
            start_date: dateStr,
            end_date: endDateStr,
            days_of_week: daysOfWeek,
            start_clock: normStartClock,
            end_clock: normEndClock,
            tz_offset_minutes: 60,
          },
          idempotencyKey || crypto.randomUUID(),
        );
        setRecurringOutcome(res.data);
        onSuccess?.();
      } else {
        const res = await createReservationApi(
          {
            room_id: roomId,
            start_time: startIso,
            end_time: endIso,
            motif: cleanedMotif,
            usage_type: usageType,
            headcount,
            required_equipment: equipment,
          },
          idempotencyKey || crypto.randomUUID(),
        );
        setOutcome(res.data);
        onSuccess?.();
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setRefusal({
          ruleCode: err.ruleCode,
          code: err.code,
          message: err.message,
        });
        if (err.status === 409 && err.alternatives.length > 0) {
          setAlternatives(err.alternatives);
        }
      } else {
        setRefusal({
          ruleCode: null,
          code: "UNKNOWN_ERROR",
          message: "Erreur lors de la réservation.",
        });
      }
    } finally {
      setSubmitting(false);
    }
  }

  function handleFormSubmit(e: FormEvent) {
    e.preventDefault();
    void submitBooking();
  }

  function handleApplyAlternative(alt: AlternativeSlotOut) {
    setRoomId(alt.room_id);
    setDateStr(alt.proposed_start.slice(0, 10));
    setStartClock(toLocalTimeInput(alt.proposed_start, startClock));
    setEndClock(toLocalTimeInput(alt.proposed_end, endClock));
    setRefusal(null);
    setAlternatives([]);
    setAltAppliedHint(
      `Alternative appliquée : ${alt.room_code} le ${formatFrenchShortDate(alt.proposed_start.slice(0, 10))} (${toLocalTimeInput(alt.proposed_start)}–${toLocalTimeInput(alt.proposed_end)}). Cliquez sur « ${t("bookingSubmit")} » pour confirmer.`,
    );
    rotateKey();
  }

  return (
    <>
      <div
        className="fixed inset-0 z-50 flex justify-end bg-slate-950/50 backdrop-blur-sm"
        role="dialog"
        aria-modal="true"
        aria-labelledby="booking-drawer-title"
      >
        <div className="lg-modal flex h-full w-full max-w-xl flex-col overflow-hidden border-s border-[var(--glass-border-specular)]">
          <div className="flex items-center justify-between border-b border-[var(--glass-border-subtle)] px-5 py-4">
            <div className="flex items-center gap-2.5">
              <CalendarClock className="h-5 w-5 text-[var(--ubma-emerald)]" />
              <h2
                id="booking-drawer-title"
                className="font-display text-base font-bold text-[var(--text-primary)]"
              >
                {t("bookingTitle")}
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

          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            <div className="grid grid-cols-2 gap-1.5 rounded-2xl border border-[var(--glass-border-subtle)] bg-slate-100/80 p-1">
              <button
                type="button"
                onClick={() => {
                  setIsRecurring(false);
                  rotateKey();
                }}
                className={`min-h-[38px] rounded-xl px-3 text-xs font-semibold transition ${
                  !isRecurring
                    ? "bg-white text-[var(--ubma-emerald)] shadow-sm"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                Réservation ponctuelle
              </button>
              <button
                type="button"
                onClick={() => {
                  setIsRecurring(true);
                  if (dateStr) {
                    if (!endDateStr || endDateStr <= dateStr) {
                      setEndDateStr(addDaysToDateStr(dateStr, 28));
                    }
                    if (daysOfWeek.length === 0) {
                      setDaysOfWeek([pythonWeekdayFromDateStr(dateStr)]);
                    }
                  }
                  rotateKey();
                }}
                className={`inline-flex min-h-[38px] items-center justify-center gap-1.5 rounded-xl px-3 text-xs font-semibold transition ${
                  isRecurring
                    ? "bg-white text-[var(--ubma-blue)] shadow-sm"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                <Repeat className="h-3.5 w-3.5" />
                Série récurrente
              </button>
            </div>

            {outcome ? (
              outcome.arbitrage_required ? (
                <div className="space-y-3 rounded-2xl border border-[var(--ubma-gold)] bg-[var(--ubma-gold-soft)] p-4">
                  <div className="flex items-center gap-2 text-[var(--ubma-gold)]">
                    <ShieldAlert className="h-5 w-5" />
                    <h3 className="text-sm font-bold">
                      Arbitrage déclenché (RG-08)
                    </h3>
                  </div>
                  <p className="text-xs text-[var(--text-primary)]">
                    Votre demande prioritaire est en attente d&apos;arbitrage et le demandeur initialement positionné sur ce créneau a été notifié.
                  </p>
                  {isGovernanceRole(user?.role) ? (
                    <Link
                      href="/arbitrage"
                      onClick={onClose}
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl bg-[var(--ubma-gold-strong)] px-3.5 text-xs font-semibold text-white"
                    >
                      {t("bookingGoArbitrage")}
                      <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" />
                    </Link>
                  ) : null}
                </div>
              ) : (
                <div className="space-y-3 rounded-2xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] p-4">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-[var(--ubma-emerald)]">
                      <CheckCircle2 className="h-5 w-5" />
                      <h3 className="text-sm font-semibold">
                        {t("bookingSuccessTitle")}
                      </h3>
                    </div>
                    {outcome.reservation.status === "confirmee" ? (
                      <button
                        type="button"
                        onClick={() => setQrModalOpen(true)}
                        className="inline-flex min-h-[34px] items-center gap-1.5 rounded-xl bg-[var(--ubma-emerald-strong)] px-3 text-xs font-semibold text-white"
                      >
                        <QrCode className="h-3.5 w-3.5" />
                        <span>{t("bookingQrPass")}</span>
                      </button>
                    ) : null}
                  </div>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Statut : <strong className="font-mono">{outcome.reservation.status}</strong>
                  </p>
                </div>
              )
            ) : null}

            {recurringOutcome ? (
              <div className="space-y-2 rounded-2xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] p-4 text-xs text-[var(--text-primary)]">
                <p className="font-semibold text-[var(--ubma-emerald)]">
                  Série créée : {recurringOutcome.booked.length} créneau(x) réservé(s)
                </p>
                <p>
                  Arbitrages : {recurringOutcome.arbitrage.length} · Conflits :{" "}
                  {recurringOutcome.conflicts.length}
                </p>
              </div>
            ) : null}

            {altAppliedHint ? (
              <div className="flex items-start gap-2 rounded-2xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] p-3.5 text-xs font-medium text-[var(--ubma-emerald)]">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{altAppliedHint}</span>
              </div>
            ) : null}

            {refusal ? (
              <div
                role="alert"
                className="space-y-1.5 rounded-2xl border border-[var(--ubma-crimson)]/40 bg-[var(--ubma-crimson-soft)] p-3.5 text-xs text-[var(--ubma-crimson)]"
              >
                <div className="flex items-center gap-2 font-bold">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>
                    Demande refusée
                    {refusal.ruleCode ? ` · ${refusal.ruleCode}` : ""}
                  </span>
                  {refusal.ruleCode ? (
                    <span className="rounded bg-white/80 px-1.5 py-0.5 font-mono text-[10px] font-bold text-[var(--ubma-crimson)]">
                      {refusal.ruleCode}
                    </span>
                  ) : null}
                </div>
                <p className="font-medium leading-relaxed">{refusal.message}</p>
              </div>
            ) : null}

            <form onSubmit={handleFormSubmit} noValidate className="space-y-4">
              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">
                  {t("bookingTargetRoom")}
                </label>
                <select
                  value={roomId}
                  onChange={(e) => {
                    setRoomId(e.target.value);
                    rotateKey();
                  }}
                  className="min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
                >
                  {rooms.map((r) => {
                    const roomCap = isExamMode
                      ? (r.exam_capacity ??
                        Math.max(1, Math.floor(r.max_capacity / 2)))
                      : r.max_capacity;
                    const capLabel = isExamMode
                      ? `Examen: ${roomCap} pl.`
                      : `${roomCap} pl.`;
                    const maintLabel =
                      r.status === "maintenance"
                        ? " [Indisponible — Maintenance]"
                        : "";
                    const bloc = inferBlocFromCode(r.code);
                    return (
                      <option key={r.id} value={r.id}>
                        {r.code} — {r.name} · {bloc} ·{" "}
                        {formatSpaceType(r.space_type, locale)} · {capLabel}
                        {maintLabel}
                      </option>
                    );
                  })}
                  {!selectedRoom && prefill?.roomId ? (
                    <option value={prefill.roomId}>
                      {prefill.roomCode || prefill.roomId}
                    </option>
                  ) : null}
                </select>

                {selectedRoom ? (
                  <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px]">
                    <span className="rounded-lg bg-slate-100 px-2 py-0.5 font-mono font-semibold text-slate-700">
                      {inferBlocFromCode(selectedRoom.code)} ·{" "}
                      {formatSpaceType(selectedRoom.space_type, locale)}
                    </span>
                    <span
                      className={`rounded-lg px-2 py-0.5 font-mono font-semibold ${
                        isExamMode
                          ? "bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {isExamMode
                        ? `Capacité examen : ${selectedExamCap} pl. (RG-07)`
                        : `Capacité : ${selectedRoom.max_capacity} pl.`}
                    </span>
                    {maintenanceSelected ? (
                      <span className="inline-flex items-center gap-1 rounded-lg bg-[var(--ubma-crimson-soft)] px-2 py-0.5 font-semibold text-[var(--ubma-crimson)]">
                        <Wrench className="h-3 w-3" />
                        Indisponible — Maintenance
                      </span>
                    ) : null}
                  </div>
                ) : null}
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">
                    {t("bookingDate")}
                  </label>
                  <input
                    type="date"
                    value={dateStr}
                    onChange={(e) => {
                      const nextDate = e.target.value;
                      setDateStr(nextDate);
                      if (nextDate) {
                        const nextWd = pythonWeekdayFromDateStr(nextDate);
                        setDaysOfWeek((prev) =>
                          prev.length <= 1 ? [nextWd] : prev,
                        );
                        setEndDateStr((prevEnd) =>
                          !prevEnd || prevEnd <= nextDate
                            ? addDaysToDateStr(nextDate, 28)
                            : prevEnd,
                        );
                      }
                      rotateKey();
                    }}
                    required
                    className="tabular-nums min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">
                    {t("bookingStart")}
                  </label>
                  <input
                    type="time"
                    value={startClock}
                    onChange={(e) => {
                      setStartClock(e.target.value);
                      rotateKey();
                    }}
                    required
                    className="tabular-nums min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">
                    {t("bookingEnd")}
                  </label>
                  <input
                    type="time"
                    value={endClock}
                    onChange={(e) => {
                      setEndClock(e.target.value);
                      rotateKey();
                    }}
                    required
                    className="tabular-nums min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">
                    {t("bookingUsageType")}
                  </label>
                  <select
                    value={usageType}
                    onChange={(e) => {
                      setUsageType(e.target.value as ReservationUsageType);
                      rotateKey();
                    }}
                    className="min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
                  >
                    {USAGE_OPTIONS.map((opt) => (
                      <option key={opt} value={opt}>
                        {formatUsageType(opt, locale)}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">
                    {t("bookingHeadcount")}
                    {effectiveCap > 0 ? ` (${headcount}/${effectiveCap})` : ""}
                  </label>
                  <input
                    type="number"
                    min={1}
                    value={headcount}
                    onChange={(e) => {
                      setHeadcount(Math.max(1, Number(e.target.value) || 1));
                      rotateKey();
                    }}
                    required
                    className={`tabular-nums min-h-[44px] w-full rounded-xl border bg-[var(--bg-elevated)] px-3 text-sm text-[var(--text-primary)] outline-none ${
                      capacityExceeded
                        ? "border-[var(--ubma-gold)]"
                        : "border-[var(--glass-border-subtle)] focus:border-[var(--ubma-emerald)]"
                    }`}
                  />
                </div>
              </div>

              {capacityExceeded || weekendSelected || maintenanceSelected ? (
                <div className="space-y-1 rounded-xl border border-[var(--ubma-gold)]/50 bg-[var(--ubma-gold-soft)] px-3 py-2 text-[11px] font-medium text-[var(--ubma-gold)]">
                  {capacityExceeded ? (
                    <p className="flex items-center gap-1.5">
                      <Info className="h-3.5 w-3.5 shrink-0" />
                      Effectif ({headcount}) supérieur à la capacité{" "}
                      {isExamMode ? "examen" : "maximale"} ({effectiveCap}) —
                      refus RG-07 attendu côté serveur.
                    </p>
                  ) : null}
                  {weekendSelected ? (
                    <p className="flex items-center gap-1.5">
                      <Info className="h-3.5 w-3.5 shrink-0" />
                      Vendredi / samedi sélectionné — les bâtiments sont fermés
                      (refus RG-05 attendu).
                    </p>
                  ) : null}
                  {maintenanceSelected ? (
                    <p className="flex items-center gap-1.5">
                      <Info className="h-3.5 w-3.5 shrink-0" />
                      Salle en maintenance — indisponible à la réservation
                      (refus RG-06 / RG-14 attendu).
                    </p>
                  ) : null}
                </div>
              ) : null}

              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">
                  {t("bookingMotif")}
                </label>
                <input
                  type="text"
                  required
                  minLength={2}
                  value={motif}
                  onChange={(e) => {
                    setMotif(e.target.value);
                    rotateKey();
                  }}
                  placeholder="Cours / Examen / Réunion UBMAsys"
                  className="min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
                />
              </div>

              <div className="space-y-2">
                <span className="block text-xs font-medium text-[var(--text-secondary)]">
                  {t("bookingEquipment")}
                </span>
                <div className="flex flex-wrap gap-2">
                  {EQUIPMENT_KEYS.map((key) => {
                    const active = Boolean(equipment[key]);
                    return (
                      <button
                        key={key}
                        type="button"
                        onClick={() => {
                          setEquipment((prev) => ({ ...prev, [key]: !active }));
                          rotateKey();
                        }}
                        className={`min-h-[38px] rounded-xl border px-3 font-mono text-xs uppercase transition ${
                          active
                            ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                            : "border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)]"
                        }`}
                      >
                        {key}
                      </button>
                    );
                  })}
                </div>
              </div>

              {isRecurring ? (
                <div className="space-y-3 rounded-2xl border border-[var(--ubma-blue)]/30 bg-[var(--ubma-blue-soft)]/40 p-3.5">
                  <div className="space-y-1">
                    <label className="block text-[11px] font-medium text-[var(--text-secondary)]">
                      {t("bookingRecurringEnd")}
                    </label>
                    <input
                      type="date"
                      min={dateStr}
                      value={endDateStr}
                      onChange={(e) => {
                        setEndDateStr(e.target.value);
                        rotateKey();
                      }}
                      className="tabular-nums min-h-[40px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-white px-3 text-xs text-[var(--text-primary)]"
                    />
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      { label: "L", val: 0 },
                      { label: "Ma", val: 1 },
                      { label: "Me", val: 2 },
                      { label: "J", val: 3 },
                      { label: "V", val: 4 },
                      { label: "S", val: 5 },
                      { label: "D", val: 6 },
                    ].map((day) => {
                      const active = daysOfWeek.includes(day.val);
                      return (
                        <button
                          key={day.val}
                          type="button"
                          onClick={() => {
                            setDaysOfWeek((prev) =>
                              active
                                ? prev.filter((d) => d !== day.val)
                                : [...prev, day.val],
                            );
                            rotateKey();
                          }}
                          className={`h-8 w-8 rounded-lg border font-mono text-xs font-semibold ${
                            active
                              ? "border-[var(--ubma-blue)] bg-[var(--ubma-blue-soft)] text-[var(--ubma-blue)]"
                              : "border-[var(--glass-border-subtle)] bg-white text-[var(--text-muted)]"
                          }`}
                        >
                          {day.label}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ) : null}

              <button
                type="submit"
                disabled={submitting}
                className="min-h-[46px] w-full rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-sm font-semibold text-white transition hover:opacity-95 disabled:opacity-50"
              >
                {submitting ? "…" : t("bookingSubmit")}
              </button>
            </form>

            {alternatives.length > 0 ? (
              <div className="space-y-2.5 rounded-2xl border border-[var(--ubma-gold)] bg-[var(--ubma-gold-soft)] p-4">
                <h3 className="text-xs font-bold uppercase tracking-wide text-[var(--ubma-gold)]">
                  Créneau indisponible — {alternatives.length} alternative
                  {alternatives.length > 1 ? "s" : ""} compatible
                  {alternatives.length > 1 ? "s" : ""}
                </h3>
                <div className="space-y-2">
                  {alternatives.map((alt, idx) => {
                    const altRoom = rooms.find((r) => r.id === alt.room_id);
                    const blocLabel = altRoom
                      ? inferBlocFromCode(altRoom.code)
                      : alt.same_building
                        ? "Même bloc"
                        : "Autre bloc";
                    return (
                      <div
                        key={`${alt.room_id}-${alt.proposed_start}-${idx}`}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--glass-border-subtle)] bg-white px-3 py-2.5"
                      >
                        <div>
                          <p className="font-mono text-xs font-bold text-[var(--text-primary)]">
                            {alt.room_code} · {blocLabel} · {alt.max_capacity} pl.
                          </p>
                          <p className="tabular-nums text-[11px] text-[var(--text-secondary)]">
                            {formatFrenchShortDate(alt.proposed_start.slice(0, 10))}{" "}
                            • {toLocalTimeInput(alt.proposed_start)}–
                            {toLocalTimeInput(alt.proposed_end)}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleApplyAlternative(alt)}
                          disabled={submitting}
                          className="min-h-[36px] rounded-lg bg-[var(--ubma-emerald-strong)] px-3 text-xs font-semibold text-white transition hover:opacity-95"
                        >
                          Choisir cette alternative
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      </div>

      {outcome && !outcome.arbitrage_required ? (
        <QrCodeModal
          open={qrModalOpen}
          title={outcome.reservation.motif}
          codeLabel={selectedRoom?.code ?? "ACCES-QR"}
          subtitle={formatAlgiersSlot(
            outcome.reservation.start_time,
            outcome.reservation.end_time,
          )}
          qrValue={`${getApiBaseUrl()}/reservations/verify-qr/${outcome.reservation.qr_access_token}`}
          downloadLabel={t("qrDownloadPng")}
          printLabel={t("qrPrintPoster")}
          onClose={() => setQrModalOpen(false)}
        />
      ) : null}
    </>
  );
}
