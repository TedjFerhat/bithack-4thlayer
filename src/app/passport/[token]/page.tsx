"use client";

import { Suspense, use, useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  Clock,
  MapPin,
  QrCode,
  ShieldCheck,
  Users,
  Wrench,
} from "lucide-react";
import {
  ApiError,
  getRoomPassportApi,
  type RoomPassportResponse,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  formatAlgiersClock,
  formatReservationStatus,
  formatRoomStatus,
  formatSpaceType,
  formatUsageType,
} from "@/lib/formatters";
import { useI18n } from "@/lib/i18n";

function RoomPassportInner({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = use(params);
  const { user } = useAuth();
  const { t, locale } = useI18n();

  const [passport, setPassport] = useState<RoomPassportResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getRoomPassportApi(token)
      .then((res) => {
        if (active) setPassport(res);
      })
      .catch((err) => {
        if (!active) return;
        setErrorMsg(
          err instanceof ApiError ? err.message : "Passeport introuvable.",
        );
      });
    return () => {
      active = false;
    };
  }, [token]);

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-8">
      <section className="lg-panel w-full max-w-md space-y-5 rounded-3xl p-6">
        <div className="flex items-center justify-between border-b border-[var(--glass-border-subtle)] pb-4">
          <div className="flex items-center gap-2.5">
            <img
              src="/ubmasys-logo.png"
              alt="UBMAsys"
              className="h-9 w-auto object-contain"
            />
            <div>
              <p className="font-display text-sm font-bold text-[var(--text-primary)]">
                UBMAsys
              </p>
              <p className="text-[11px] text-[var(--text-muted)]">
                {t("campusPassportLink")}
              </p>
            </div>
          </div>
          <Link
            href="/campus"
            className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--ubma-blue)]"
          >
            <MapPin className="h-3.5 w-3.5" />
            <span>{t("navCampus")}</span>
          </Link>
        </div>

        {errorMsg ? (
          <p className="rounded-xl bg-[var(--ubma-crimson-soft)] p-3 text-xs font-medium text-[var(--ubma-crimson)]">
            {errorMsg}
          </p>
        ) : !passport ? (
          <p className="py-8 text-center text-xs text-[var(--text-muted)]">…</p>
        ) : (
          <>
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-sm font-bold text-[var(--ubma-blue)]">
                  {passport.room.code}
                </span>
                <span
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                    passport.room.status === "maintenance"
                      ? "bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]"
                      : passport.is_occupied_now
                        ? "bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]"
                        : "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                  }`}
                >
                  {passport.room.status !== "maintenance" &&
                  passport.is_occupied_now
                    ? "Séance en cours"
                    : formatRoomStatus(passport.room.status, locale)}
                </span>
              </div>
              <h1 className="font-display text-lg font-bold text-[var(--text-primary)]">
                {passport.room.name}
              </h1>
              <p className="tabular-nums flex items-center gap-3 text-xs text-[var(--text-secondary)]">
                <span>
                  {passport.room.building_name || passport.room.building_code}
                </span>
                <span>{formatSpaceType(passport.room.space_type, locale)}</span>
                <span className="inline-flex items-center gap-1">
                  <Users className="h-3.5 w-3.5" />
                  {passport.room.max_capacity}
                </span>
              </p>
            </div>

            {passport.access_pass ? (
              <div className="space-y-2 rounded-2xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] p-4">
                <div className="flex items-center gap-2 text-xs font-bold text-[var(--ubma-emerald)]">
                  <ShieldCheck className="h-4 w-4" />
                  <span>
                    {passport.access_pass.valid
                      ? "Accès autorisé · Présence enregistrée (Occupation réelle RG-11)"
                      : t("bookingQrPass")}
                  </span>
                </div>
                <p className="text-xs text-[var(--text-primary)]">
                  {formatUsageType(passport.access_pass.usage_type, locale)} ·{" "}
                  {formatAlgiersClock(passport.access_pass.start_time)}–
                  {formatAlgiersClock(passport.access_pass.end_time)}
                </p>
                <p className="flex items-center gap-1.5 font-mono text-[11px] text-[var(--text-secondary)]">
                  <QrCode className="h-3.5 w-3.5" />
                  <span className="truncate">
                    {passport.access_pass.qr_access_token}
                  </span>
                </p>
              </div>
            ) : user ? (
              <div className="rounded-2xl border border-[var(--glass-border-subtle)] bg-slate-50 px-3.5 py-2.5 text-xs text-[var(--text-secondary)]">
                Aucune réservation confirmée active pour votre compte sur ce créneau.
              </div>
            ) : (
              <Link
                href="/login"
                className="flex min-h-[40px] w-full items-center justify-center rounded-xl border border-[var(--ubma-blue)] bg-[var(--ubma-blue-soft)] px-3 text-xs font-semibold text-[var(--ubma-blue)]"
              >
                Se connecter pour valider l&apos;accès &amp; la présence réelle
              </Link>
            )}

            {(passport.today_schedule ?? []).length > 0 ? (
              <div className="space-y-2 rounded-2xl border border-[var(--glass-border-subtle)] p-3.5">
                <p className="font-mono text-[11px] font-bold uppercase tracking-wide text-[var(--text-muted)]">
                  Programme d&apos;aujourd&apos;hui (
                  {(passport.today_schedule ?? []).length})
                </p>
                <div className="space-y-2">
                  {(passport.today_schedule ?? []).map((item) => (
                    <div
                      key={item.id}
                      className={`space-y-1 rounded-xl border p-2.5 text-xs ${
                        item.is_current
                          ? "border-[var(--ubma-gold)] bg-[var(--ubma-gold-soft)]/50"
                          : "border-[var(--glass-border-subtle)] bg-slate-50/70"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <span className="tabular-nums font-mono font-bold text-[var(--text-primary)]">
                          {formatAlgiersClock(item.start_time)}–
                          {formatAlgiersClock(item.end_time)}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-bold text-[var(--ubma-blue)]">
                            {item.requester_role}
                          </span>
                          {item.is_current ? (
                            <span className="rounded bg-[var(--ubma-gold-strong)] px-1.5 py-0.5 text-[10px] font-semibold text-white">
                              En cours
                            </span>
                          ) : (
                            <span className="rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-[var(--text-secondary)]">
                              {formatReservationStatus(item.status, locale)}
                            </span>
                          )}
                        </div>
                      </div>
                      <p className="font-semibold text-[var(--text-primary)]">
                        {item.motif}
                      </p>
                      <p className="text-[11px] text-[var(--text-muted)]">
                        {formatUsageType(item.usage_type, locale)}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="rounded-xl border border-[var(--glass-border-subtle)] p-3">
                <p className="text-[11px] text-[var(--text-muted)]">Tickets</p>
                <p className="tabular-nums mt-0.5 flex items-center gap-1 font-mono font-bold text-[var(--text-primary)]">
                  <CheckCircle2 className="h-3.5 w-3.5 text-[var(--ubma-emerald)]" />
                  {passport.active_tickets_count}
                </p>
              </div>
              <div className="rounded-xl border border-[var(--glass-border-subtle)] p-3">
                <p className="text-[11px] text-[var(--text-muted)]">Examen</p>
                <p className="tabular-nums mt-0.5 flex items-center gap-1 font-mono font-bold text-[var(--ubma-gold)]">
                  <Clock className="h-3.5 w-3.5" />
                  {passport.next_exam_in_minutes !== null
                    ? `${passport.next_exam_in_minutes} min`
                    : "—"}
                </p>
              </div>
            </div>

            <Link
              href={
                user
                  ? `/maintenance?room=${passport.room.id}`
                  : `/login`
              }
              className="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-[var(--ubma-crimson-strong)] px-4 text-xs font-semibold text-white"
            >
              <Wrench className="h-4 w-4" />
              <span>{t("reportFault")}</span>
            </Link>
          </>
        )}
      </section>
    </main>
  );
}

export default function RoomPassportPage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  return (
    <Suspense
      fallback={
        <main className="flex min-h-screen items-center justify-center p-6">
          <div className="lg-panel flex items-center gap-2.5 rounded-2xl px-6 py-4 font-display text-xs font-semibold">
            <img
              src="/ubmasys-logo.png"
              alt="UBMAsys"
              className="h-8 w-auto object-contain"
            />
            <span>UBMAsys</span>
          </div>
        </main>
      }
    >
      <RoomPassportInner params={params} />
    </Suspense>
  );
}
