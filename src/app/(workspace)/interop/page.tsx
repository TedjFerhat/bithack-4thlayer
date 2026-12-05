"use client";

import { useEffect, useState } from "react";
import {
  Building2,
  CalendarRange,
  CheckCircle2,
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
  getPropertyUnitsApi,
  interopAccessibleRoomsApi,
  interopAvailabilityApi,
  interopReserveApi,
  interopSeriesApi,
  type AccessibleRoomOut,
  type InteropRoomAvailability,
  type InteropSeriesResponse,
  type PropertyUnitOut,
} from "@/lib/api";
import { isGovernanceRole, useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

type InteropTab = "ap01" | "ap02" | "ap03" | "arena";

export default function InteropPage() {
  const { user } = useAuth();
  const { t } = useI18n();
  const { cachedRooms } = useWorkspace();

  const allowed = isGovernanceRole(user?.role);

  const [tab, setTab] = useState<InteropTab>("ap01");
  const [departments, setDepartments] = useState<PropertyUnitOut[]>([]);
  const [departmentId, setDepartmentId] = useState("");
  const [semester, setSemester] = useState("2026-S1");
  const [accessibleRooms, setAccessibleRooms] = useState<AccessibleRoomOut[]>([]);
  const [accessibleBusy, setAccessibleBusy] = useState(false);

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

  const [seriesStartDate, setSeriesStartDate] = useState("2026-12-06");
  const [seriesEndDate, setSeriesEndDate] = useState("2027-01-10");
  const [seriesWeekday, setSeriesWeekday] = useState(6);
  const [seriesMotif, setSeriesMotif] = useState("Cours magistral R2 (W4)");
  const [seriesUsage, setSeriesUsage] = useState<"cours_regulier" | "examen">(
    "cours_regulier",
  );
  const [seriesHeadcount, setSeriesHeadcount] = useState(35);
  const [seriesResult, setSeriesResult] = useState<{
    data: InteropSeriesResponse;
    ms: number;
  } | null>(null);
  const [seriesBusy, setSeriesBusy] = useState(false);

  const [emdHeadcount, setEmdHeadcount] = useState(60);
  const [emdResult, setEmdResult] = useState<string | null>(null);

  const [stressRunning, setStressRunning] = useState(false);
  const [stressStats, setStressStats] = useState<{
    ok201: number;
    conflict409: number;
    other: number;
    durationMs: number;
    winnerId: string | null;
  } | null>(null);

  useEffect(() => {
    if (!allowed) return;
    getPropertyUnitsApi("departement")
      .then((units) => {
        setDepartments(units);
        if (units.length > 0) {
          setDepartmentId(units[0].id);
        }
      })
      .catch(() => {
        return;
      });
  }, [allowed]);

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

  async function runAccessibleRooms() {
    if (!departmentId) return;
    setAccessibleBusy(true);
    setErrorMsg(null);
    try {
      const list = await interopAccessibleRoomsApi(departmentId, semester);
      setAccessibleRooms(list);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Erreur AP-01.");
    } finally {
      setAccessibleBusy(false);
    }
  }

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
      setErrorMsg(
        err instanceof ApiError
          ? err.code
            ? `[${err.code}] ${err.message}`
            : err.message
          : "Erreur réservation.",
      );
    }
  }

  async function runSeriesImport() {
    if (!activeRoomId) return;
    setSeriesBusy(true);
    setErrorMsg(null);
    setSeriesResult(null);
    try {
      const res = await interopSeriesApi(
        {
          room_id: activeRoomId,
          department_id: departmentId || undefined,
          motif: seriesMotif.trim() || "Cours R2",
          usage_type: seriesUsage,
          headcount: seriesHeadcount,
          required_equipment: {},
          start_date: seriesStartDate,
          end_date: seriesEndDate,
          days_of_week: [seriesWeekday],
          start_clock: `${startClock}:00`,
          end_clock: `${endClock}:00`,
          tz_offset_minutes: 60,
        },
        crypto.randomUUID(),
      );
      setSeriesResult({ data: res.data, ms: res.latencyMs });
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError
          ? err.code
            ? `[${err.code}] ${err.message}`
            : err.message
          : "Erreur série W4.",
      );
    } finally {
      setSeriesBusy(false);
    }
  }

  async function runEmdExamCheck() {
    if (!activeRoomId) return;
    setErrorMsg(null);
    setEmdResult(null);
    try {
      const res = await interopReserveApi(
        {
          source: "R2",
          room_id: activeRoomId,
          start_time: `${dateStr}T${startClock}:00+01:00`,
          end_time: `${dateStr}T${endClock}:00+01:00`,
          motif: "Examen EMD (Vérification RG-07)",
          usage_type: "examen",
          headcount: emdHeadcount,
          required_equipment: {},
        },
        crypto.randomUUID(),
      );
      setEmdResult(
        `Accepté (${res.status}) · Réservation examen #${res.data.reservation.id.slice(0, 8)} (${res.latencyMs} ms)`,
      );
    } catch (err) {
      if (err instanceof ApiError) {
        setEmdResult(
          `Refusé (${err.status}) · ${err.code ?? "RG-07"}: ${err.message}`,
        );
      } else {
        setEmdResult("Erreur contrôle EMD.");
      }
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

  const tabs: { id: InteropTab; label: string }[] = [
    { id: "ap01", label: "AP-01 · Salles accessibles" },
    { id: "ap02", label: "AP-02 · Disponibilité + Règle" },
    { id: "ap03", label: "AP-03 / W4 · Série & EMD" },
    { id: "arena", label: "Arène Concurrence 20x" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl font-bold tracking-tight text-[var(--text-primary)]">
            {t("navInterop")}
          </h1>
          <p className="text-xs text-[var(--text-secondary)]">
            M5 · R2 (EDT) & R6 (Manifestations) · AP-01..AP-03 · PostgreSQL btree_gist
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

      <div className="flex flex-wrap gap-2">
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={`min-h-[38px] rounded-xl px-4 text-xs font-semibold transition ${
              tab === item.id
                ? "bg-[var(--ubma-blue-strong)] text-white"
                : "lg-panel text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {errorMsg ? (
        <p className="rounded-xl bg-[var(--ubma-crimson-soft)] px-4 py-2.5 text-xs font-medium text-[var(--ubma-crimson)]">
          {errorMsg}
        </p>
      ) : null}

      {tab === "ap01" ? (
        <section className="lg-panel space-y-4 rounded-2xl p-5">
          <div className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-[var(--ubma-blue)]" />
            <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
              AP-01 · Salles accessibles par département et semestre
            </h2>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <select
              value={departmentId}
              onChange={(e) => setDepartmentId(e.target.value)}
              className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs sm:col-span-2"
            >
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code} — {d.name}
                </option>
              ))}
            </select>

            <input
              type="text"
              value={semester}
              onChange={(e) => setSemester(e.target.value)}
              placeholder="2026-S1"
              className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-xs"
            />

            <button
              type="button"
              disabled={accessibleBusy || !departmentId}
              onClick={runAccessibleRooms}
              className="inline-flex min-h-[40px] items-center justify-center gap-1.5 rounded-xl bg-[var(--ubma-blue-strong)] px-4 text-xs font-semibold text-white disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              <span>{accessibleBusy ? "…" : "GET /interop/accessible-rooms"}</span>
            </button>
          </div>

          {accessibleRooms.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--glass-border-subtle)] text-[var(--text-muted)]">
                    <th className="py-2 pr-3 font-medium">Salle</th>
                    <th className="py-2 pr-3 font-medium">Mode</th>
                    <th className="py-2 pr-3 font-medium">Cap.</th>
                    <th className="py-2 pr-3 font-medium">Cap. Examen</th>
                    <th className="py-2 font-medium">Créneaux partagés (AT-02)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--glass-border-subtle)]">
                  {accessibleRooms.map((r) => (
                    <tr key={r.room_id}>
                      <td className="py-2 pr-3 font-semibold text-[var(--text-primary)]">
                        {r.room_code} · {r.room_name}
                      </td>
                      <td className="py-2 pr-3">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                            r.access_mode === "shared"
                              ? "bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]"
                              : "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                          }`}
                        >
                          {r.access_mode}
                        </span>
                      </td>
                      <td className="tabular-nums py-2 pr-3 font-mono">
                        {r.nominal_capacity}
                      </td>
                      <td className="tabular-nums py-2 pr-3 font-mono">
                        {r.exam_capacity}
                      </td>
                      <td className="py-2 font-mono text-[11px] text-[var(--text-secondary)]">
                        {r.shared_slots.length > 0
                          ? r.shared_slots
                              .map((s) => `${s.day} ${s.start}-${s.end}`)
                              .join(" | ")
                          : "Exclusif"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>
      ) : null}

      {tab === "ap02" ? (
        <section className="lg-panel space-y-4 rounded-2xl p-5">
          <div className="flex items-center gap-2">
            <Network className="h-4 w-4 text-[var(--ubma-emerald)]" />
            <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
              AP-02 · Disponibilité avec code règle (RG-04..RG-14) & Idempotency-Key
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
            <div className="space-y-2">
              <p className="tabular-nums font-mono text-xs text-[var(--ubma-blue)]">
                {availResult.rooms.filter((r) => r.availability === "libre").length}{" "}
                salles libres / {availResult.rooms.length} · {availResult.ms} ms
              </p>
              {availResult.rooms.length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {availResult.rooms.slice(0, 14).map((r) => (
                    <span
                      key={r.room_id}
                      className={`rounded-lg border px-2 py-1 font-mono text-[11px] ${
                        r.availability === "libre"
                          ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                          : "border-[var(--ubma-crimson)] bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]"
                      }`}
                    >
                      {r.room_code} · {r.availability}
                      {r.rule_code ? ` (${r.rule_code})` : ""}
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
      ) : null}

      {tab === "ap03" ? (
        <section className="space-y-4">
          <div className="lg-panel space-y-4 rounded-2xl p-5">
            <div className="flex items-center gap-2">
              <CalendarRange className="h-4 w-4 text-[var(--ubma-blue)]" />
              <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
                AP-03 / W4 · Série hebdomadaire R2 (jours fériés & conflits)
              </h2>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <select
                value={activeRoomId}
                onChange={(e) => setRoomId(e.target.value)}
                className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs"
              >
                {cachedRooms.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.code} — {r.name} (cap {r.nominal_capacity} / exam {r.exam_capacity ?? r.nominal_capacity})
                  </option>
                ))}
              </select>

              <select
                value={departmentId}
                onChange={(e) => setDepartmentId(e.target.value)}
                className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs"
              >
                <option value="">Sans filtre département (AT-02)</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.code} — {d.name}
                  </option>
                ))}
              </select>

              <input
                type="text"
                value={seriesMotif}
                onChange={(e) => setSeriesMotif(e.target.value)}
                className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-xs"
              />
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
              <input
                type="date"
                value={seriesStartDate}
                onChange={(e) => setSeriesStartDate(e.target.value)}
                className="tabular-nums min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-2.5 text-xs"
              />
              <input
                type="date"
                value={seriesEndDate}
                onChange={(e) => setSeriesEndDate(e.target.value)}
                className="tabular-nums min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-2.5 text-xs"
              />
              <select
                value={seriesWeekday}
                onChange={(e) => setSeriesWeekday(Number(e.target.value))}
                className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-2.5 text-xs"
              >
                <option value={6}>Dimanche</option>
                <option value={0}>Lundi</option>
                <option value={1}>Mardi</option>
                <option value={2}>Mercredi</option>
                <option value={3}>Jeudi</option>
              </select>
              <select
                value={seriesUsage}
                onChange={(e) =>
                  setSeriesUsage(e.target.value as "cours_regulier" | "examen")
                }
                className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-2.5 text-xs"
              >
                <option value="cours_regulier">Cours régulier</option>
                <option value="examen">Examen (RG-07)</option>
              </select>
              <input
                type="number"
                min={1}
                value={seriesHeadcount}
                onChange={(e) => setSeriesHeadcount(Number(e.target.value))}
                className="tabular-nums min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-2.5 text-xs"
              />
              <button
                type="button"
                disabled={seriesBusy || !activeRoomId}
                onClick={runSeriesImport}
                className="min-h-[40px] rounded-xl bg-[var(--ubma-blue-strong)] px-3 text-xs font-semibold text-white disabled:opacity-50"
              >
                {seriesBusy ? "…" : "POST /interop/series"}
              </button>
            </div>

            {seriesResult ? (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] p-3 text-xs">
                  <p className="font-semibold text-[var(--ubma-emerald)]">
                    Créées ({seriesResult.data.created.length}) · {seriesResult.ms} ms
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-[var(--text-secondary)]">
                    {seriesResult.data.created.map((c) => c.start_time.slice(0, 10)).join(", ") || "—"}
                  </p>
                </div>
                <div className="rounded-xl border border-[var(--ubma-gold)] bg-[var(--ubma-gold-soft)] p-3 text-xs">
                  <p className="font-semibold text-[var(--ubma-gold)]">
                    Jours fériés ignorés ({seriesResult.data.skipped_holidays.length})
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-[var(--text-secondary)]">
                    {seriesResult.data.skipped_holidays
                      .map((h) => `${h.date} (${h.rule_code})`)
                      .join(", ") || "Aucun"}
                  </p>
                </div>
                <div className="rounded-xl border border-[var(--ubma-crimson)] bg-[var(--ubma-crimson-soft)] p-3 text-xs">
                  <p className="font-semibold text-[var(--ubma-crimson)]">
                    Conflits ({seriesResult.data.conflicts.length})
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-[var(--text-secondary)]">
                    {seriesResult.data.conflicts
                      .map((c) => `${c.start_time.slice(0, 10)}: ${c.reason}`)
                      .join(" | ") || "Aucun"}
                  </p>
                </div>
              </div>
            ) : null}
          </div>

          <div className="lg-panel space-y-3 rounded-2xl p-5">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-[var(--ubma-gold)]" />
              <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
                Contrôle capacité EMD (RG-07) via R2
              </h2>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <input
                type="number"
                min={1}
                value={emdHeadcount}
                onChange={(e) => setEmdHeadcount(Number(e.target.value))}
                className="tabular-nums min-h-[38px] w-32 rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-xs"
              />
              <button
                type="button"
                onClick={runEmdExamCheck}
                className="min-h-[38px] rounded-xl bg-[var(--ubma-gold-strong)] px-4 text-xs font-semibold text-white"
              >
                Tester import EMD (usage=examen)
              </button>
              {emdResult ? (
                <span className="font-mono text-xs text-[var(--text-primary)]">
                  {emdResult}
                </span>
              ) : null}
            </div>
          </div>
        </section>
      ) : null}

      {tab === "arena" ? (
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
      ) : null}
    </div>
  );
}
