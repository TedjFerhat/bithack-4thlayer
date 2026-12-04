"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  QrCode,
  Repeat,
  ShieldAlert,
  X,
} from "lucide-react";
import {
  ApiError,
  createRecurringReservationApi,
  createReservationApi,
  type AlternativeSlotOut,
  type EquipmentKey,
  type RecurringReservationOutcome,
  type ReservationCreateOutcome,
  type ReservationUsageType,
  type RoomOut,
} from "@/lib/api";
import { isGovernanceRole, useAuth } from "@/lib/auth";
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

function toLocalDateInput(iso?: string): string {
  if (iso && iso.length >= 10) return iso.slice(0, 10);
  const tomorrow = new Date(Date.now() + 86400_000);
  return tomorrow.toISOString().slice(0, 10);
}

function toLocalTimeInput(iso?: string, fallback = "08:00"): string {
  if (!iso) return fallback;
  const match = iso.match(/T(\d{2}:\d{2})/);
  return match ? match[1] : fallback;
}

export function BookingDrawer({
  open,
  prefill,
  rooms,
  onClose,
  onSuccess,
}: BookingDrawerProps) {
  const { user } = useAuth();
  const { t } = useI18n();

  const [roomId, setRoomId] = useState("");
  const [dateStr, setDateStr] = useState("");
  const [startClock, setStartClock] = useState("08:30");
  const [endClock, setEndClock] = useState("10:30");
  const [usageType, setUsageType] = useState<ReservationUsageType>("reunion");
  const [headcount, setHeadcount] = useState(20);
  const [motif, setMotif] = useState("");
  const [equipment, setEquipment] = useState<Record<string, boolean>>({});
  const [isRecurring, setIsRecurring] = useState(false);
  const [endDateStr, setEndDateStr] = useState("");
  const [daysOfWeek, setDaysOfWeek] = useState<number[]>([0]);

  const [idempotencyKey, setIdempotencyKey] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [alternatives, setAlternatives] = useState<AlternativeSlotOut[]>([]);
  const [outcome, setOutcome] = useState<ReservationCreateOutcome | null>(null);
  const [recurringOutcome, setRecurringOutcome] =
    useState<RecurringReservationOutcome | null>(null);

  useEffect(() => {
    if (!open) return;
    queueMicrotask(() => {
      const defaultRoom = prefill?.roomId || rooms[0]?.id || "";
      setRoomId(defaultRoom);
      setDateStr(toLocalDateInput(prefill?.startTime));
      setStartClock(toLocalTimeInput(prefill?.startTime, "08:30"));
      setEndClock(toLocalTimeInput(prefill?.endTime, "10:30"));
      setUsageType(
        user?.role === "A1"
          ? "usage_libre"
          : prefill?.usageType || "reunion",
      );
      setHeadcount(prefill?.headcount || 20);
      setMotif(prefill?.motif || "");
      setEquipment(prefill?.requiredEquipment || {});
      setIsRecurring(false);
      setEndDateStr(toLocalDateInput(prefill?.startTime));
      setDaysOfWeek([0]);
      setIdempotencyKey(crypto.randomUUID());
      setErrorMsg(null);
      setAlternatives([]);
      setOutcome(null);
      setRecurringOutcome(null);
    });
  }, [open, prefill, rooms, user?.role]);

  const selectedRoom = useMemo(
    () => rooms.find((r) => r.id === roomId) ?? null,
    [rooms, roomId],
  );

  const rotateKey = () => {
    setIdempotencyKey(crypto.randomUUID());
  };

  if (!open) return null;

  async function submitBooking(override?: {
    roomId: string;
    startIso: string;
    endIso: string;
  }) {
    const targetRoomId = override?.roomId ?? roomId;
    if (!targetRoomId) {
      setErrorMsg("Veuillez sélectionner une salle.");
      return;
    }

    const startIso =
      override?.startIso ?? `${dateStr}T${startClock}:00+01:00`;
    const endIso =
      override?.endIso ?? `${dateStr}T${endClock}:00+01:00`;

    setSubmitting(true);
    setErrorMsg(null);
    setAlternatives([]);
    setOutcome(null);
    setRecurringOutcome(null);

    try {
      if (isRecurring && !override) {
        const res = await createRecurringReservationApi(
          {
            room_id: targetRoomId,
            motif: motif.trim() || "Séance récurrente",
            usage_type: usageType,
            headcount,
            required_equipment: equipment,
            start_date: dateStr,
            end_date: endDateStr,
            days_of_week: daysOfWeek.length > 0 ? daysOfWeek : [0],
            start_clock: `${startClock}:00`,
            end_clock: `${endClock}:00`,
            tz_offset_minutes: 60,
          },
          idempotencyKey,
        );
        setRecurringOutcome(res.data);
        onSuccess?.();
      } else {
        const res = await createReservationApi(
          {
            room_id: targetRoomId,
            start_time: startIso,
            end_time: endIso,
            motif: motif.trim() || "Réservation R13",
            usage_type: usageType,
            headcount,
            required_equipment: equipment,
          },
          idempotencyKey,
        );
        setOutcome(res.data);
        onSuccess?.();
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMsg(err.message);
        if (err.status === 409 && err.alternatives.length > 0) {
          setAlternatives(err.alternatives);
        }
      } else {
        setErrorMsg("Erreur lors de la réservation.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  function handleFormSubmit(e: FormEvent) {
    e.preventDefault();
    submitBooking();
  }

  function handleSelectAlternative(alt: AlternativeSlotOut) {
    setRoomId(alt.room_id);
    setDateStr(alt.proposed_start.slice(0, 10));
    setStartClock(toLocalTimeInput(alt.proposed_start, startClock));
    setEndClock(toLocalTimeInput(alt.proposed_end, endClock));
    const nextKey = crypto.randomUUID();
    setIdempotencyKey(nextKey);
    submitBooking({
      roomId: alt.room_id,
      startIso: alt.proposed_start,
      endIso: alt.proposed_end,
    });
  }

  const maxCap = selectedRoom?.max_capacity ?? prefill?.maxCapacity ?? 0;
  const capacityExceeded = maxCap > 0 && headcount > maxCap;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/65 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="booking-drawer-title"
    >
      <div className="lg-modal flex h-full w-full max-w-lg flex-col overflow-hidden border-s border-[var(--glass-border-specular)]">
        <div className="flex items-center justify-between border-b border-[var(--glass-border-subtle)] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <CalendarClock className="h-5 w-5 text-[var(--ubma-emerald)]" />
            <h2
              id="booking-drawer-title"
              className="text-base font-semibold text-[var(--text-primary)]"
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

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {outcome ? (
            outcome.arbitrage_required ? (
              <div className="space-y-3 rounded-2xl border border-[var(--ubma-gold)] bg-[var(--ubma-gold-soft)] p-4">
                <div className="flex items-center gap-2 text-[var(--ubma-gold)]">
                  <ShieldAlert className="h-5 w-5" />
                  <h3 className="text-sm font-semibold">
                    {t("bookingArbitrageTitle")}
                  </h3>
                </div>
                <ol className="space-y-1.5 text-xs text-[var(--text-primary)]">
                  <li>{t("bookingArbitrageStep1")}</li>
                  <li>{t("bookingArbitrageStep2")}</li>
                  <li>{t("bookingArbitrageStep3")}</li>
                </ol>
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
                <div className="flex items-center gap-2 text-[var(--ubma-emerald)]">
                  <CheckCircle2 className="h-5 w-5" />
                  <h3 className="text-sm font-semibold">
                    {t("bookingSuccessTitle")} ({outcome.reservation.status})
                  </h3>
                </div>
                <div className="flex items-center gap-2 rounded-xl border border-[var(--glass-border-subtle)] px-3 py-2 font-mono text-xs text-[var(--text-primary)]">
                  <QrCode className="h-4 w-4 text-[var(--ubma-emerald)]" />
                  <span className="truncate">
                    {t("bookingQrPass")}: {outcome.reservation.qr_access_token}
                  </span>
                </div>
              </div>
            )
          ) : null}

          {recurringOutcome ? (
            <div className="space-y-2 rounded-2xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] p-4 text-xs text-[var(--text-primary)]">
              <p className="font-semibold text-[var(--ubma-emerald)]">
                W3 Série créée : {recurringOutcome.booked.length} créneau(x) réservé(s)
              </p>
              <p>
                Arbitrages : {recurringOutcome.arbitrage.length} · Conflits :{" "}
                {recurringOutcome.conflicts.length}
              </p>
            </div>
          ) : null}

          {errorMsg ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-2xl bg-[var(--ubma-crimson-soft)] p-3.5 text-xs font-medium text-[var(--ubma-crimson)]"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          ) : null}

          {alternatives.length > 0 ? (
            <div className="space-y-2.5 rounded-2xl border border-[var(--ubma-gold)] bg-[var(--ubma-gold-soft)] p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--ubma-gold)]">
                {t("bookingConflictTitle")} ({alternatives.length})
              </h3>
              <div className="space-y-2">
                {alternatives.map((alt, idx) => (
                  <div
                    key={`${alt.room_id}-${alt.proposed_start}-${idx}`}
                    className="lg-chip flex flex-wrap items-center justify-between gap-2 rounded-xl px-3 py-2.5"
                  >
                    <div>
                      <p className="font-mono text-xs font-bold text-[var(--text-primary)]">
                        {alt.room_code} · {alt.max_capacity} {t("capacityLabel")}
                      </p>
                      <p className="tabular-nums text-[11px] text-[var(--text-secondary)]">
                        {alt.proposed_start.slice(0, 10)}{" "}
                        {toLocalTimeInput(alt.proposed_start)}–
                        {toLocalTimeInput(alt.proposed_end)} ·{" "}
                        {alt.same_building ? t("sameBuilding") : t("otherBuilding")}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleSelectAlternative(alt)}
                      disabled={submitting}
                      className="min-h-[36px] rounded-lg bg-[var(--ubma-emerald-strong)] px-3 text-xs font-semibold text-white"
                    >
                      {t("bookingChooseAlt")}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          ) : null}

          <form onSubmit={handleFormSubmit} className="space-y-4">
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
                {rooms.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.code} — {r.name} ({r.max_capacity} {t("capacityLabel")})
                  </option>
                ))}
                {!selectedRoom && prefill?.roomId ? (
                  <option value={prefill.roomId}>
                    {prefill.roomCode || prefill.roomId}
                  </option>
                ) : null}
              </select>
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
                    setDateStr(e.target.value);
                    rotateKey();
                  }}
                  required
                  className="tabular-nums min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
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
                  className="tabular-nums min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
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
                  className="tabular-nums min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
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
                  disabled={user?.role === "A1"}
                  onChange={(e) => {
                    setUsageType(e.target.value as ReservationUsageType);
                    rotateKey();
                  }}
                  className="min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)] disabled:opacity-60"
                >
                  {USAGE_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">
                  {t("bookingHeadcount")}
                  {maxCap > 0 ? ` (${headcount}/${maxCap})` : ""}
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
                  className={`tabular-nums min-h-[44px] w-full rounded-xl border bg-transparent px-3 text-sm text-[var(--text-primary)] outline-none ${
                    capacityExceeded
                      ? "border-[var(--ubma-crimson)]"
                      : "border-[var(--glass-border-subtle)] focus:border-[var(--ubma-emerald)]"
                  }`}
                />
              </div>
            </div>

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
                placeholder="Cours / Examen / Réunion PUI-UBMA"
                className="min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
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
                      className={`lg-chip min-h-[38px] rounded-xl px-3 font-mono text-xs uppercase transition ${
                        active
                          ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                          : "text-[var(--text-secondary)]"
                      }`}
                    >
                      {key}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="rounded-2xl border border-[var(--glass-border-subtle)] p-3.5">
              <label className="flex cursor-pointer items-center justify-between gap-2 text-xs font-medium text-[var(--text-primary)]">
                <span className="flex items-center gap-2">
                  <Repeat className="h-4 w-4 text-[var(--ubma-blue)]" />
                  {t("bookingRecurringToggle")}
                </span>
                <input
                  type="checkbox"
                  checked={isRecurring}
                  onChange={(e) => {
                    setIsRecurring(e.target.checked);
                    rotateKey();
                  }}
                  className="h-4 w-4 accent-[var(--ubma-emerald)]"
                />
              </label>

              {isRecurring ? (
                <div className="mt-3 space-y-3 border-t border-[var(--glass-border-subtle)] pt-3">
                  <div className="space-y-1">
                    <label className="block text-[11px] text-[var(--text-muted)]">
                      {t("bookingRecurringEnd")}
                    </label>
                    <input
                      type="date"
                      value={endDateStr}
                      onChange={(e) => {
                        setEndDateStr(e.target.value);
                        rotateKey();
                      }}
                      className="tabular-nums min-h-[40px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-xs text-[var(--text-primary)]"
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
                          className={`lg-chip h-8 w-8 rounded-lg font-mono text-xs ${
                            active
                              ? "border-[var(--ubma-blue)] text-[var(--ubma-blue)]"
                              : "text-[var(--text-muted)]"
                          }`}
                        >
                          {day.label}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ) : null}
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="min-h-[46px] w-full rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-sm font-semibold text-white transition hover:opacity-95 disabled:opacity-50"
            >
              {submitting ? "…" : t("bookingSubmit")}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
