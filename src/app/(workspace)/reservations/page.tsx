"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { CalendarPlus, Check, QrCode, X } from "lucide-react";
import { QrCodeModal } from "@/components/qr/qr-code-modal";
import { useWorkspace } from "@/components/shell/workspace-context";
import {
  ApiError,
  decideReservationApi,
  getApiBaseUrl,
  listReservationsApi,
  verifyReservationQrApi,
  type ReservationOut,
} from "@/lib/api";
import { isGovernanceRole, useAuth } from "@/lib/auth";
import { formatReservationStatus, formatUsageType } from "@/lib/formatters";
import { useI18n } from "@/lib/i18n";

export default function ReservationsPage() {
  const { user } = useAuth();
  const { t, locale } = useI18n();
  const { openBookingDrawer, cachedRooms, bookingVersion } = useWorkspace();

  const [tab, setTab] = useState<"mine" | "validate">("mine");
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

  const canValidate = isGovernanceRole(user?.role);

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

  const myReservations = useMemo(
    () =>
      allReservations.filter((res) =>
        user ? res.requester_id === user.id : true,
      ),
    [allReservations, user],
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

        <button
          type="button"
          onClick={() => openBookingDrawer(null)}
          className="inline-flex min-h-[42px] items-center gap-2 rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-xs font-semibold text-white transition hover:opacity-95"
        >
          <CalendarPlus className="h-4 w-4" />
          <span>{t("newReservation")}</span>
        </button>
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

      {errorMsg ? (
        <div
          role="alert"
          className="rounded-xl bg-[var(--ubma-crimson-soft)] px-4 py-2.5 text-xs font-medium text-[var(--ubma-crimson)]"
        >
          {errorMsg}
        </div>
      ) : null}

      {tab === "mine" ? (
        myReservations.length === 0 ? (
          <div className="lg-panel rounded-2xl p-10 text-center text-sm text-[var(--text-muted)]">
            {t("calendarNoEvents")}
          </div>
        ) : (
          <div className="lg-panel divide-y divide-[var(--glass-border-subtle)] overflow-hidden rounded-2xl">
            {myReservations.map((res) => (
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
                </div>

                <div className="flex flex-wrap items-center gap-2">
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
