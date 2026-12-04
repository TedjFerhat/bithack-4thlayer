"use client";

import { useState } from "react";
import {
  ExternalLink,
  Network,
  Play,
  RotateCcw,
  ShieldAlert,
  Trash2,
  Zap,
} from "lucide-react";
import { useWorkspace } from "@/components/shell/workspace-context";
import {
  ApiError,
  createReservationApi,
  decideReservationApi,
  getApiBaseUrl,
  interopAvailabilityApi,
  interopReserveApi,
  type InteropRoomAvailability,
} from "@/lib/api";
import { isGovernanceRole, useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

export default function InteropPage() {
  const { user } = useAuth();
  const { t } = useI18n();
  const { cachedRooms } = useWorkspace();

  const allowed = isGovernanceRole(user?.role);

  const [source, setSource] = useState<"R2" | "R6">("R6");
  const [roomId, setRoomId] = useState("");
  const [dateStr, setDateStr] = useState("2026-12-10");
  const [startClock, setStartClock] = useState("09:00");
  const [endClock, setEndClock] = useState("11:00");
  const [idempotencyKey, setIdempotencyKey] = useState("");

  const [availResult, setAvailResult] = useState<{
    rooms: InteropRoomAvailability[];
    ms: number;
  } | null>(null);
  const [bookingResult, setBookingResult] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [stressRunning, setStressRunning] = useState(false);
  const [stressStats, setStressStats] = useState<{
    ok201: number;
    conflict409: number;
    other: number;
    durationMs: number;
    winnerId: string | null;
  } | null>(null);

  if (!allowed) {
    return (
      <div className="lg-panel flex items-center gap-3 rounded-2xl border border-[var(--ubma-crimson)] p-6 text-sm text-[var(--ubma-crimson)]">
        <ShieldAlert className="h-5 w-5 shrink-0" />
        <span>{t("arbitrageDenied")}</span>
      </div>
    );
  }

  const activeRoomId = roomId || cachedRooms[0]?.id || "";
  const swaggerUrl = `${getApiBaseUrl()}/docs`;

  async function runAvailability() {
    setErrorMsg(null);
    try {
      const res = await interopAvailabilityApi({
        start_time: `${dateStr}T${startClock}:00+01:00`,
        end_time: `${dateStr}T${endClock}:00+01:00`,
        min_capacity: 10,
        equipment: [],
      });
      setAvailResult({ rooms: res.data.rooms ?? [], ms: res.latencyMs });
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Erreur R2/R6.");
    }
  }

  async function runIdempotentReserve(reuseKey: boolean) {
    if (!activeRoomId) return;
    setErrorMsg(null);
    const key = reuseKey && idempotencyKey ? idempotencyKey : crypto.randomUUID();
    setIdempotencyKey(key);
    try {
      const res = await interopReserveApi(
        {
          source,
          room_id: activeRoomId,
          start_time: `${dateStr}T${startClock}:00+01:00`,
          end_time: `${dateStr}T${endClock}:00+01:00`,
          motif: `Import ${source} UBMAsys`,
          usage_type: source === "R2" ? "cours_regulier" : "evenement",
          headcount: 15,
          required_equipment: {},
        },
        key,
      );
      setBookingResult(
        `HTTP ${res.status} · id=${res.data.reservation.id.slice(0, 8)} · replay=${String(
          res.data.idempotent_replay,
        )} (${res.latencyMs} ms)`,
      );
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Erreur réservation.");
    }
  }

  async function runConcurrencyTest() {
    if (!activeRoomId) {
      setErrorMsg("Ajoutez au moins une salle sur /map avant le test.");
      return;
    }
    setStressRunning(true);
    setErrorMsg(null);
    const started = performance.now();
    const startIso = `${dateStr}T14:00:00+01:00`;
    const endIso = `${dateStr}T16:00:00+01:00`;

    const calls = Array.from({ length: 20 }, () =>
      createReservationApi(
        {
          room_id: activeRoomId,
          start_time: startIso,
          end_time: endIso,
          motif: "Test concurrence btree_gist (20x)",
          usage_type: "cours_regulier",
          headcount: 10,
          required_equipment: {},
        },
        crypto.randomUUID(),
      ),
    );

    const settled = await Promise.allSettled(calls);
    let ok201 = 0;
    let conflict409 = 0;
    let other = 0;
    let winnerId: string | null = null;

    for (const item of settled) {
      if (item.status === "fulfilled") {
        ok201 += 1;
        winnerId = item.value.data.reservation.id;
      } else if (
        item.reason instanceof ApiError &&
        item.reason.status === 409
      ) {
        conflict409 += 1;
      } else {
        other += 1;
      }
    }

    setStressStats({
      ok201,
      conflict409,
      other,
      durationMs: Math.round(performance.now() - started),
      winnerId,
    });
    setStressRunning(false);
  }

  async function cleanupStressWinner() {
    if (!stressStats?.winnerId) return;
    await decideReservationApi(stressStats.winnerId, { action: "cancel" });
    setStressStats(null);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl font-bold tracking-tight text-[var(--text-primary)]">
            {t("navInterop")}
          </h1>
          <p className="text-xs text-[var(--text-secondary)]">
            M5 · R2 (EDT) & R6 (Manifestations) · PostgreSQL btree_gist
          </p>
        </div>

        <a
          href={swaggerUrl}
          target="_blank"
          rel="noreferrer"
          className="lg-panel inline-flex min-h-[40px] items-center gap-2 rounded-xl px-4 text-xs font-semibold text-[var(--ubma-blue)]"
        >
          <ExternalLink className="h-3.5 w-3.5" />
          <span>{t("interopSwagger")}</span>
        </a>
      </div>

      {errorMsg ? (
        <p className="rounded-xl bg-[var(--ubma-crimson-soft)] px-4 py-2.5 text-xs font-medium text-[var(--ubma-crimson)]">
          {errorMsg}
        </p>
      ) : null}

      <section className="lg-panel space-y-4 rounded-2xl p-5">
        <div className="flex items-center gap-2">
          <Network className="h-4 w-4 text-[var(--ubma-emerald)]" />
          <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
            R2 / R6 Explorer & Idempotency-Key
          </h2>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
          <select
            value={source}
            onChange={(e) => setSource(e.target.value as "R2" | "R6")}
            className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs"
          >
            <option value="R6">R6 · Manifestations</option>
            <option value="R2">R2 · Emploi du Temps</option>
          </select>

          <select
            value={activeRoomId}
            onChange={(e) => setRoomId(e.target.value)}
            className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs sm:col-span-2"
          >
            {cachedRooms.map((r) => (
              <option key={r.id} value={r.id}>
                {r.code} — {r.name}
              </option>
            ))}
          </select>

          <input
            type="date"
            value={dateStr}
            onChange={(e) => setDateStr(e.target.value)}
            className="tabular-nums min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-xs"
          />

          <div className="flex gap-1.5">
            <input
              type="time"
              value={startClock}
              onChange={(e) => setStartClock(e.target.value)}
              className="tabular-nums min-h-[40px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-2 text-xs"
            />
            <input
              type="time"
              value={endClock}
              onChange={(e) => setEndClock(e.target.value)}
              className="tabular-nums min-h-[40px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-2 text-xs"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={runAvailability}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl bg-[var(--ubma-blue-strong)] px-4 text-xs font-semibold text-white"
          >
            <Play className="h-3.5 w-3.5" />
            <span>POST /interop/availability</span>
          </button>

          <button
            type="button"
            onClick={() => runIdempotentReserve(false)}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-xs font-semibold text-white"
          >
            <span>POST /interop/reservations</span>
          </button>

          {idempotencyKey ? (
            <button
              type="button"
              onClick={() => runIdempotentReserve(true)}
              className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl border border-[var(--ubma-gold)] px-3.5 text-xs font-semibold text-[var(--ubma-gold)]"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              <span>Replay Idempotency-Key</span>
            </button>
          ) : null}
        </div>

        {availResult ? (
          <div className="space-y-1.5">
            <p className="tabular-nums font-mono text-xs text-[var(--ubma-blue)]">
              {availResult.rooms.filter((r) => r.availability === "libre").length}{" "}
              salles libres / {availResult.rooms.length} · {availResult.ms} ms
            </p>
            {availResult.rooms.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {availResult.rooms.slice(0, 8).map((r) => (
                  <span
                    key={r.room_id}
                    className="rounded-lg border border-[var(--glass-border-subtle)] bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[11px] text-[var(--text-secondary)]"
                  >
                    {r.room_code} · {r.availability}
                  </span>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}

        {bookingResult ? (
          <p className="tabular-nums font-mono text-xs text-[var(--ubma-emerald)]">
            {bookingResult}
          </p>
        ) : null}
      </section>

      <section className="lg-panel space-y-4 rounded-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Zap className="h-4 w-4 text-[var(--ubma-gold)]" />
            <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
              {t("interopConcurrencyBtn")}
            </h2>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={stressRunning}
              onClick={runConcurrencyTest}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-[var(--ubma-gold-strong)] px-4 text-xs font-semibold text-white disabled:opacity-50"
            >
              <Zap className="h-3.5 w-3.5" />
              <span>{stressRunning ? "…" : t("interopConcurrencyBtn")}</span>
            </button>

            {stressStats?.winnerId ? (
              <button
                type="button"
                onClick={cleanupStressWinner}
                className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-[var(--glass-border-subtle)] px-3 text-xs font-medium text-[var(--text-secondary)]"
              >
                <Trash2 className="h-3.5 w-3.5" />
                <span>{t("interopCleanTest")}</span>
              </button>
            ) : null}
          </div>
        </div>

        {stressStats ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] p-3">
              <p className="text-[11px] text-[var(--ubma-emerald)]">
                201 Created
              </p>
              <p className="tabular-nums font-mono text-2xl font-bold text-[var(--ubma-emerald)]">
                {stressStats.ok201}
              </p>
            </div>
            <div className="rounded-xl border border-[var(--ubma-crimson)] bg-[var(--ubma-crimson-soft)] p-3">
              <p className="text-[11px] text-[var(--ubma-crimson)]">
                409 Conflict (GiST)
              </p>
              <p className="tabular-nums font-mono text-2xl font-bold text-[var(--ubma-crimson)]">
                {stressStats.conflict409}
              </p>
            </div>
            <div className="rounded-xl border border-[var(--glass-border-subtle)] p-3">
              <p className="text-[11px] text-[var(--text-muted)]">Autres</p>
              <p className="tabular-nums font-mono text-2xl font-bold text-[var(--text-primary)]">
                {stressStats.other}
              </p>
            </div>
            <div className="rounded-xl border border-[var(--glass-border-subtle)] p-3">
              <p className="text-[11px] text-[var(--text-muted)]">Durée</p>
              <p className="tabular-nums font-mono text-2xl font-bold text-[var(--text-primary)]">
                {stressStats.durationMs} ms
              </p>
            </div>
          </div>
        ) : null}
      </section>
    </div>
  );
}
