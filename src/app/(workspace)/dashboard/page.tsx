"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  BarChart3,
  Building2,
  CheckCircle2,
  Clock,
  Layers,
  LayoutDashboard,
  RefreshCw,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
  Wrench,
} from "lucide-react";
import {
  getDashboardBlocsApi,
  getDashboardSummaryApi,
  type DashboardBlocRow,
  type DashboardBlocsResponse,
  type DashboardSummaryResponse,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface DeptComparisonRow {
  department_id: string | null;
  department_code: string;
  department_name: string;
  attributed_rooms_count: number;
  total_seats: number;
  exam_seats: number;
  reserved_hours: number;
  real_occupied_hours: number;
  reserved_pct: number;
  real_pct: number;
  pending_validations_count: number;
  open_tickets_count: number;
}

interface TrendPoint {
  date: string;
  label: string;
  reserved_hours: number;
  real_occupied_hours: number;
}

interface HourlyPoint {
  hour_label: string;
  reserved_sessions: number;
  real_sessions: number;
}

interface RoomUtilRow {
  room_id: string;
  room_code: string;
  room_name: string;
  nominal_capacity: number;
  reserved_hours: number;
  real_occupied_hours: number;
  utilization_pct: number;
}

interface PatrimonyHealth {
  total_items: number;
  inventory_by_condition: {
    bon: number;
    moyen: number;
    a_renover: number;
  };
  recurring_fault_rooms: Array<{
    room_id: string;
    room_code: string;
    room_name: string;
    ticket_count: number;
    latest_ticket_number: string;
  }>;
}

export default function DashboardPage() {
  const { user } = useAuth();
  const [data, setData] = useState<DashboardSummaryResponse | null>(null);
  const [blocsData, setBlocsData] = useState<DashboardBlocsResponse | null>(
    null,
  );
  const [selectedBloc, setSelectedBloc] = useState<string>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadSummary = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [summaryRes, blocsRes] = await Promise.all([
        getDashboardSummaryApi(),
        getDashboardBlocsApi(),
      ]);
      setData(summaryRes);
      setBlocsData(blocsRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de chargement");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSummary();
  }, [loadSummary]);

  const metrics = data?.metrics ?? {};
  const blocRows: DashboardBlocRow[] =
    blocsData?.blocs ??
    ((metrics.blocks as DashboardBlocRow[] | undefined) ?? []);
  const visibleBlocs =
    selectedBloc === "all"
      ? blocRows
      : blocRows.filter((b) => b.building_code === selectedBloc);

  const trend14d = (metrics.trend_14d as TrendPoint[] | undefined) ?? [];
  const maxTrendH = Math.max(
    1,
    ...trend14d.map((d) => Math.max(d.reserved_hours, d.real_occupied_hours)),
  );
  const hourlyLoad = (metrics.hourly_load as HourlyPoint[] | undefined) ?? [];
  const maxHourly = Math.max(
    1,
    ...hourlyLoad.map((h) => Math.max(h.reserved_sessions, h.real_sessions)),
  );
  const deptComparison =
    (metrics.departments_comparison as DeptComparisonRow[] | undefined) ?? [];
  const topRooms =
    (metrics.top_utilized_rooms as RoomUtilRow[] | undefined) ?? [];
  const bottomRooms =
    (metrics.bottom_utilized_rooms as RoomUtilRow[] | undefined) ?? [];
  const patrimony = metrics.patrimony_health as PatrimonyHealth | undefined;

  return (
    <div className="space-y-6">
      <div className="lg-panel flex flex-wrap items-center justify-between gap-4 rounded-3xl p-5">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]">
            <LayoutDashboard className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="font-display text-xl font-bold text-[var(--text-primary)]">
                Tableau de bord {data?.dashboard_code ?? ""}
              </h1>
              {user ? (
                <span className="rounded-lg bg-[var(--ubma-blue-soft)] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--ubma-blue)]">
                  {user.role}
                  {user.sub_role ? ` · ${user.sub_role}` : ""}
                </span>
              ) : null}
            </div>
            <p className="text-xs text-[var(--text-secondary)]">
              Horloge effective :{" "}
              <span className="font-mono">
                {data?.effective_now
                  ? new Date(data.effective_now).toLocaleString("fr-FR")
                  : "—"}
              </span>
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void loadSummary()}
          className="lg-chip inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-semibold text-[var(--text-primary)]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          <span>Actualiser</span>
        </button>
      </div>

      {error ? (
        <div className="rounded-2xl border border-[var(--ubma-crimson)] bg-[var(--ubma-crimson-soft)] p-4 text-sm text-[var(--ubma-crimson)]">
          {error}
        </div>
      ) : null}

      {data?.dashboard_code === "TB-01" ? (
        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Salles & Capacités ({String(metrics.department_name ?? "Département")})
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--text-primary)]">
                {String(metrics.attributed_rooms_count ?? 0)} salles
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                {String(metrics.total_nominal_capacity ?? 0)} places ·{" "}
                {String(metrics.total_exam_capacity ?? 0)} exam (RG-07)
              </p>
            </div>

            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Occupation Réservée vs Réelle (RG-11)
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-emerald)]">
                {String(metrics.real_occupancy_pct ?? 0)}% /{" "}
                {String(metrics.reserved_occupancy_pct ?? 0)}%
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                {String(metrics.real_occupied_hours ?? 0)}h réelles /{" "}
                {String(metrics.reserved_hours ?? 0)}h réservées (écart{" "}
                {String(metrics.no_show_gap_pct ?? 0)}%)
              </p>
            </div>

            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Séances R2 non utilisées
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-crimson)]">
                {String(metrics.r2_unused_sessions_count ?? 0)}
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                attendance_opened = false
              </p>
            </div>

            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Validations en attente (RG-03)
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-amber)]">
                {String(metrics.pending_reservations_count ?? 0)}
              </p>
              <Link
                href="/reservations"
                className="mt-1 inline-block text-[11px] font-semibold text-[var(--ubma-blue)] hover:underline"
              >
                Valider les demandes →
              </Link>
            </div>

            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Salles en maintenance / Examens
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--text-primary)]">
                {String(metrics.impacted_maintenance_rooms_count ?? 0)} /{" "}
                {String(metrics.upcoming_exams_count ?? 0)}
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                {String(metrics.active_tickets_count ?? 0)} tickets ouverts
              </p>
            </div>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <div className="lg-panel rounded-3xl p-5">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
                <Building2 className="h-4 w-4 text-[var(--ubma-blue)]" />
                <span>Blocs attribués au département</span>
              </h2>
              <div className="space-y-3">
                {blocRows.map((b) => (
                  <div
                    key={b.building_code}
                    className="rounded-2xl border border-[var(--glass-border-subtle)] bg-[var(--bg-canvas)] p-3.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-[var(--ubma-blue)]">
                        {b.building_code} · {b.building_name}
                      </span>
                      <span className="font-mono text-[11px] text-[var(--text-secondary)]">
                        {b.rooms_total} salles · {b.nominal_capacity_total} pl. (exam{" "}
                        {b.exam_capacity_total})
                      </span>
                    </div>
                    <div className="mt-2 space-y-1">
                      <div className="flex items-center justify-between text-[11px]">
                        <span>Réservé ({b.reserved_hours}h)</span>
                        <span className="font-mono">{b.reserved_pct}%</span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                        <div
                          className="h-full rounded-full bg-[var(--ubma-blue)]"
                          style={{ width: `${b.reserved_pct}%` }}
                        />
                      </div>
                      <div className="flex items-center justify-between text-[11px]">
                        <span>Réel ({b.real_occupied_hours}h)</span>
                        <span className="font-mono text-[var(--ubma-emerald)]">
                          {b.real_pct}%
                        </span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                        <div
                          className="h-full rounded-full bg-[var(--ubma-emerald)]"
                          style={{ width: `${b.real_pct}%` }}
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="lg-panel rounded-3xl p-5">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
                <Layers className="h-4 w-4 text-[var(--ubma-gold)]" />
                <span>Amphithéâtres partagés — Créneaux hebdomadaires (AT-02)</span>
              </h2>
              {(blocsData?.shared_amphis ?? []).length > 0 ? (
                <div className="space-y-3">
                  {(blocsData?.shared_amphis ?? []).map((sa) => (
                    <div
                      key={sa.room_id}
                      className="rounded-2xl border border-[var(--glass-border-subtle)] bg-[var(--bg-canvas)] p-3.5"
                    >
                      <p className="font-mono text-xs font-bold text-[var(--text-primary)]">
                        {sa.room_code} · {sa.room_name} ({sa.building_code})
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {sa.slots.map((s, idx) => (
                          <span
                            key={`${sa.room_id}-${idx}`}
                            className="rounded-lg bg-[var(--ubma-gold-soft)] px-2 py-1 font-mono text-[11px] font-semibold text-[var(--ubma-gold)]"
                          >
                            {s.day.toUpperCase()} {s.start}–{s.end}
                          </span>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-[var(--text-secondary)]">
                  Aucun créneau sur amphithéâtre partagé.
                </p>
              )}
            </div>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <div className="lg-panel rounded-3xl p-5">
              <h2 className="mb-3 text-sm font-bold text-[var(--text-primary)]">
                Heures par Filière / Programme académique
              </h2>
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--glass-border-subtle)] text-[var(--text-muted)]">
                    <th className="py-2">Programme</th>
                    <th className="py-2">Séances</th>
                    <th className="py-2">Réservé</th>
                    <th className="py-2">Réel</th>
                  </tr>
                </thead>
                <tbody>
                  {(
                    (metrics.academic_programs as Array<{
                      program: string;
                      sessions: number;
                      reserved_hours: number;
                      real_hours: number;
                    }> | undefined) ?? []
                  ).map((p) => (
                    <tr
                      key={p.program}
                      className="border-b border-[var(--glass-border-subtle)] last:border-0"
                    >
                      <td className="py-2 font-semibold text-[var(--text-primary)]">
                        {p.program}
                      </td>
                      <td className="py-2 font-mono">{p.sessions}</td>
                      <td className="py-2 font-mono">{p.reserved_hours}h</td>
                      <td className="py-2 font-mono text-[var(--ubma-emerald)]">
                        {p.real_hours}h
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="lg-panel rounded-3xl p-5">
              <h2 className="mb-3 text-sm font-bold text-[var(--text-primary)]">
                Répartition par Type d&apos;usage (Cours, TD, TP, Examen)
              </h2>
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--glass-border-subtle)] text-[var(--text-muted)]">
                    <th className="py-2">Usage</th>
                    <th className="py-2">Séances</th>
                    <th className="py-2">Réservé</th>
                    <th className="py-2">Réel</th>
                  </tr>
                </thead>
                <tbody>
                  {(
                    (metrics.usage_breakdown as Array<{
                      type: string;
                      sessions: number;
                      reserved_hours: number;
                      real_hours: number;
                    }> | undefined) ?? []
                  ).map((u) => (
                    <tr
                      key={u.type}
                      className="border-b border-[var(--glass-border-subtle)] last:border-0"
                    >
                      <td className="py-2 font-mono font-semibold text-[var(--ubma-blue)]">
                        {u.type}
                      </td>
                      <td className="py-2 font-mono">{u.sessions}</td>
                      <td className="py-2 font-mono">{u.reserved_hours}h</td>
                      <td className="py-2 font-mono text-[var(--ubma-emerald)]">
                        {u.real_hours}h
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      ) : null}

      {data?.dashboard_code === "TB-02" ? (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">Tickets en retard</p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-crimson)]">
                {String(metrics.overdue_tickets_count ?? 0)}
              </p>
            </div>
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">Pannes récurrentes (MA-05)</p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-crimson)]">
                {Array.isArray(metrics.recurring_fault_tickets)
                  ? metrics.recurring_fault_tickets.length
                  : 0}
              </p>
            </div>
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">Salles bloquées (RG-14)</p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-amber)]">
                {String(metrics.blocking_maintenance_rooms_count ?? 0)}
              </p>
            </div>
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Demandes &gt; 48h / Biens HS
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--text-primary)]">
                {String(metrics.pending_48h_validation_count ?? 0)} /{" "}
                {String(metrics.hors_service_inventory_count ?? 0)}
              </p>
            </div>
          </div>

          <div className="lg-panel rounded-3xl p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
                <Clock className="h-4 w-4 text-[var(--ubma-crimson)]" />
                <span>File prioritaire — Tickets en retard en tête</span>
              </h2>
              <Link
                href="/maintenance"
                className="text-xs font-semibold text-[var(--ubma-emerald)] hover:underline"
              >
                Ouvrir Maintenance →
              </Link>
            </div>
            {Array.isArray(metrics.overdue_tickets) &&
            metrics.overdue_tickets.length > 0 ? (
              <div className="space-y-2">
                {(
                  metrics.overdue_tickets as Array<{
                    ticket_number: string;
                    due_at: string;
                    escalation_level: number;
                    is_blocking: boolean;
                  }>
                ).map((t) => (
                  <div
                    key={t.ticket_number}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[var(--ubma-crimson)] bg-[var(--ubma-crimson-soft)] px-4 py-2.5"
                  >
                    <div className="flex items-center gap-2">
                      <AlertTriangle className="h-4 w-4 text-[var(--ubma-crimson)]" />
                      <span className="font-mono text-xs font-bold text-[var(--text-primary)]">
                        {t.ticket_number}
                      </span>
                      <span className="rounded-md bg-white/80 px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--ubma-crimson)]">
                        Escalade N{t.escalation_level}
                      </span>
                      {t.is_blocking ? (
                        <span className="rounded-md bg-[var(--ubma-crimson-strong)] px-2 py-0.5 text-[10px] font-bold text-white">
                          BLOQUANT
                        </span>
                      ) : null}
                    </div>
                    <span className="font-mono text-xs text-[var(--text-secondary)]">
                      Échéance : {new Date(t.due_at).toLocaleString("fr-FR")}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-[var(--text-secondary)]">
                Aucun ticket en retard pour le moment.
              </p>
            )}
          </div>
        </div>
      ) : null}

      {data?.dashboard_code === "TB-03" ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Patrimoine Faculté
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--text-primary)]">
                {String(metrics.total_rooms_count ?? 0)} salles
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                {String(metrics.total_nominal_capacity ?? 0)} pl. ·{" "}
                {String(metrics.total_exam_capacity ?? 0)} exam
              </p>
            </div>

            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Réservé vs Réel (RG-11)
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-emerald)]">
                {String(metrics.real_occupancy_pct ?? 0)}% /{" "}
                {String(metrics.reserved_occupancy_pct ?? 0)}%
              </p>
              <p className="mt-1 text-[11px] text-[var(--ubma-crimson)]">
                Écart No-Show : {String(metrics.no_show_gap_pct ?? 0)}%
              </p>
            </div>

            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Tickets / Escalades N2
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-crimson)]">
                {String(metrics.open_tickets_count ?? 0)} /{" "}
                {String(metrics.level_2_escalated_tickets_count ?? 0)}
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                {String(metrics.overdue_tickets_count ?? 0)} en retard SLA
              </p>
            </div>

            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Arbitrages actifs
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-amber)]">
                {String(metrics.pending_arbitrage_count ?? 0)}
              </p>
              <Link
                href="/arbitrage"
                className="mt-1 inline-block text-[11px] font-semibold text-[var(--ubma-blue)] hover:underline"
              >
                Ouvrir Arbitrage →
              </Link>
            </div>

            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Dépenses maintenance
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--text-primary)]">
                {Number(metrics.maintenance_spend_dzd ?? 0).toLocaleString("fr-FR")}{" "}
                DZD
              </p>
            </div>
          </div>

          <div className="lg-panel space-y-4 rounded-3xl p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
                <Building2 className="h-4 w-4 text-[var(--ubma-blue)]" />
                <span>Blocs de la Faculté — Physique & Opérationnel</span>
              </h2>
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  onClick={() => setSelectedBloc("all")}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                    selectedBloc === "all"
                      ? "bg-[var(--ubma-blue-strong)] text-white"
                      : "lg-chip text-[var(--text-secondary)]"
                  }`}
                >
                  Tous ({blocRows.length})
                </button>
                {blocRows.map((b) => (
                  <button
                    key={b.building_code}
                    type="button"
                    onClick={() => setSelectedBloc(b.building_code)}
                    className={`rounded-lg px-2.5 py-1 font-mono text-xs font-semibold ${
                      selectedBloc === b.building_code
                        ? "bg-[var(--ubma-blue-strong)] text-white"
                        : "lg-chip text-[var(--text-secondary)]"
                    }`}
                  >
                    {b.building_code}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-3">
              {visibleBlocs.map((b) => (
                <div
                  key={b.building_code}
                  className="space-y-3 rounded-2xl border border-[var(--glass-border-subtle)] bg-[var(--bg-canvas)] p-4"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-mono text-xs font-bold text-[var(--ubma-blue)]">
                        {b.building_code}
                      </p>
                      <p className="text-sm font-semibold text-[var(--text-primary)]">
                        {b.building_name}
                      </p>
                    </div>
                    <span className="rounded-md bg-[var(--ubma-emerald-soft)] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-[var(--ubma-emerald)]">
                      {b.condition_state}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-2 text-[11px] text-[var(--text-secondary)]">
                    <div>Surface : {b.surface_m2.toLocaleString("fr-FR")} m²</div>
                    <div>Année : {b.construction_year ?? "—"}</div>
                    <div>Niveaux : {b.floors_count}</div>
                    <div>Horaires : {b.opening_hours}</div>
                    <div>
                      Salles : {b.rooms_available} disp. / {b.rooms_maintenance} maint.
                    </div>
                    <div>
                      Places : {b.nominal_capacity_total} (exam {b.exam_capacity_total})
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between text-[11px]">
                      <span>Réservé ({b.reserved_hours}h)</span>
                      <span className="font-mono">{b.reserved_pct}%</span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                      <div
                        className="h-full rounded-full bg-[var(--ubma-blue)]"
                        style={{ width: `${b.reserved_pct}%` }}
                      />
                    </div>
                    <div className="flex items-center justify-between text-[11px]">
                      <span>Réel ({b.real_occupied_hours}h)</span>
                      <span className="font-mono text-[var(--ubma-emerald)]">
                        {b.real_pct}%
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                      <div
                        className="h-full rounded-full bg-[var(--ubma-emerald)]"
                        style={{ width: `${b.real_pct}%` }}
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--glass-border-subtle)] pt-2 text-[11px]">
                    <span className="font-mono text-[var(--text-secondary)]">
                      R7 : {b.inventory_items_count} biens · Tickets : {b.open_tickets_count} ({b.overdue_tickets_count} retard)
                    </span>
                    <span className="font-mono font-semibold text-[var(--text-primary)]">
                      {b.maintenance_cost_dzd.toLocaleString("fr-FR")} DZD
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="lg-panel overflow-x-auto rounded-3xl p-5">
            <h2 className="mb-3 text-sm font-bold text-[var(--text-primary)]">
              Comparatif des Départements & Salles Faculté
            </h2>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--glass-border-subtle)] text-[var(--text-muted)]">
                  <th className="py-2 pe-3">Département</th>
                  <th className="py-2 pe-3">Salles</th>
                  <th className="py-2 pe-3">Places (Exam)</th>
                  <th className="py-2 pe-3">Réservé %</th>
                  <th className="py-2 pe-3">Réel %</th>
                  <th className="py-2 pe-3">En attente</th>
                  <th className="py-2">Tickets</th>
                </tr>
              </thead>
              <tbody>
                {deptComparison.map((d) => (
                  <tr
                    key={d.department_code}
                    className="border-b border-[var(--glass-border-subtle)] last:border-0"
                  >
                    <td className="py-2.5 pe-3 font-semibold text-[var(--text-primary)]">
                      {d.department_name}
                    </td>
                    <td className="py-2.5 pe-3 font-mono">
                      {d.attributed_rooms_count}
                    </td>
                    <td className="py-2.5 pe-3 font-mono">
                      {d.total_seats} ({d.exam_seats})
                    </td>
                    <td className="py-2.5 pe-3 font-mono text-[var(--ubma-blue)]">
                      {d.reserved_pct}% ({d.reserved_hours}h)
                    </td>
                    <td className="py-2.5 pe-3 font-mono text-[var(--ubma-emerald)]">
                      {d.real_pct}% ({d.real_occupied_hours}h)
                    </td>
                    <td className="py-2.5 pe-3 font-mono text-[var(--ubma-amber)]">
                      {d.pending_validations_count}
                    </td>
                    <td className="py-2.5 font-mono text-[var(--ubma-crimson)]">
                      {d.open_tickets_count}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <div className="lg-panel rounded-3xl p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
                  <BarChart3 className="h-4 w-4 text-[var(--ubma-blue)]" />
                  <span>Tendance 14 jours — Réservé vs Réel</span>
                </h2>
                <span className="font-mono text-[10px] text-[var(--text-muted)]">
                  Bleu = Réservé · Vert = Réel
                </span>
              </div>
              <div className="flex h-36 items-end gap-1.5 pt-2">
                {trend14d.map((pt) => {
                  const resH = Math.round((pt.reserved_hours / maxTrendH) * 100);
                  const realH = Math.round(
                    (pt.real_occupied_hours / maxTrendH) * 100,
                  );
                  return (
                    <div
                      key={pt.date}
                      className="flex flex-1 flex-col items-center gap-1"
                      title={`${pt.date}: Réservé ${pt.reserved_hours}h / Réel ${pt.real_occupied_hours}h`}
                    >
                      <div className="flex h-28 w-full items-end justify-center gap-0.5">
                        <div
                          className="w-2 rounded-t bg-[var(--ubma-blue)] opacity-80"
                          style={{ height: `${Math.max(4, resH)}%` }}
                        />
                        <div
                          className="w-2 rounded-t bg-[var(--ubma-emerald)]"
                          style={{ height: `${Math.max(4, realH)}%` }}
                        />
                      </div>
                      <span className="font-mono text-[9px] text-[var(--text-muted)]">
                        {pt.label}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="lg-panel rounded-3xl p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
                  <Clock className="h-4 w-4 text-[var(--ubma-amber)]" />
                  <span>Charge horaire (08:00–18:00)</span>
                </h2>
                <span className="font-mono text-[10px] text-[var(--text-muted)]">
                  Séances actives par créneau
                </span>
              </div>
              <div className="flex h-36 items-end gap-1.5 pt-2">
                {hourlyLoad.map((h) => {
                  const resPct = Math.round(
                    (h.reserved_sessions / maxHourly) * 100,
                  );
                  const realPct = Math.round(
                    (h.real_sessions / maxHourly) * 100,
                  );
                  return (
                    <div
                      key={h.hour_label}
                      className="flex flex-1 flex-col items-center gap-1"
                      title={`${h.hour_label}: ${h.reserved_sessions} réservées / ${h.real_sessions} réelles`}
                    >
                      <div className="flex h-28 w-full items-end justify-center gap-0.5">
                        <div
                          className="w-2 rounded-t bg-[var(--ubma-amber)] opacity-75"
                          style={{ height: `${Math.max(4, resPct)}%` }}
                        />
                        <div
                          className="w-2 rounded-t bg-[var(--ubma-emerald)]"
                          style={{ height: `${Math.max(4, realPct)}%` }}
                        />
                      </div>
                      <span className="font-mono text-[9px] text-[var(--text-muted)]">
                        {h.hour_label.slice(0, 2)}h
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <div className="lg-panel rounded-3xl p-5">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
                <TrendingUp className="h-4 w-4 text-[var(--ubma-emerald)]" />
                <span>Top 5 Salles les plus utilisées</span>
              </h2>
              <div className="space-y-2">
                {topRooms.map((r) => (
                  <div
                    key={r.room_id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-xs"
                  >
                    <Link
                      href={`/map?room=${r.room_id}`}
                      className="font-mono font-semibold text-[var(--ubma-blue)] hover:underline"
                    >
                      {r.room_code} · {r.room_name}
                    </Link>
                    <span className="font-mono font-bold text-[var(--ubma-emerald)]">
                      {r.real_occupied_hours}h ({r.utilization_pct}%)
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="lg-panel rounded-3xl p-5">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
                <TrendingDown className="h-4 w-4 text-[var(--ubma-amber)]" />
                <span>Top 5 Salles sous-utilisées</span>
              </h2>
              <div className="space-y-2">
                {bottomRooms.map((r) => (
                  <div
                    key={r.room_id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-xs"
                  >
                    <Link
                      href={`/map?room=${r.room_id}`}
                      className="font-mono font-semibold text-[var(--ubma-blue)] hover:underline"
                    >
                      {r.room_code} · {r.room_name}
                    </Link>
                    <span className="font-mono text-[var(--text-secondary)]">
                      {r.real_occupied_hours}h ({r.utilization_pct}%)
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {patrimony ? (
            <div className="lg-panel rounded-3xl p-5">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
                  <ShieldAlert className="h-4 w-4 text-[var(--ubma-crimson)]" />
                  <span>Santé du Patrimoine R7 & Pannes récurrentes (MA-05)</span>
                </h2>
                <div className="flex gap-3 text-xs font-semibold">
                  <Link
                    href="/inventory"
                    className="text-[var(--ubma-blue)] hover:underline"
                  >
                    Inventaire R7 →
                  </Link>
                  <Link
                    href="/maintenance"
                    className="text-[var(--ubma-crimson)] hover:underline"
                  >
                    Maintenance →
                  </Link>
                </div>
              </div>
              <div className="grid gap-4 md:grid-cols-2">
                <div className="grid grid-cols-3 gap-2 text-center">
                  <div className="rounded-2xl bg-[var(--ubma-emerald-soft)] p-3">
                    <p className="text-[11px] text-[var(--ubma-emerald)]">
                      Bon / Neuf
                    </p>
                    <p className="font-mono text-xl font-bold text-[var(--ubma-emerald)]">
                      {patrimony.inventory_by_condition.bon}
                    </p>
                  </div>
                  <div className="rounded-2xl bg-[var(--ubma-gold-soft)] p-3">
                    <p className="text-[11px] text-[var(--ubma-gold)]">Moyen / Usure</p>
                    <p className="font-mono text-xl font-bold text-[var(--ubma-gold)]">
                      {patrimony.inventory_by_condition.moyen}
                    </p>
                  </div>
                  <div className="rounded-2xl bg-[var(--ubma-crimson-soft)] p-3">
                    <p className="text-[11px] text-[var(--ubma-crimson)]">
                      À rénover / HS
                    </p>
                    <p className="font-mono text-xl font-bold text-[var(--ubma-crimson)]">
                      {patrimony.inventory_by_condition.a_renover}
                    </p>
                  </div>
                </div>

                <div className="space-y-2">
                  {patrimony.recurring_fault_rooms.length > 0 ? (
                    patrimony.recurring_fault_rooms.map((rr) => (
                      <div
                        key={rr.room_id}
                        className="flex items-center justify-between rounded-xl border border-[var(--ubma-crimson)] bg-[var(--ubma-crimson-soft)] px-3 py-2 text-xs"
                      >
                        <span className="font-mono font-bold text-[var(--ubma-crimson)]">
                          {rr.room_code} · {rr.room_name}
                        </span>
                        <span className="font-mono text-[11px] text-[var(--text-primary)]">
                          {rr.ticket_count} pannes (30j) · {rr.latest_ticket_number}
                        </span>
                      </div>
                    ))
                  ) : (
                    <p className="text-xs text-[var(--text-secondary)]">
                      Aucune salle en alerte récurrente (3+ pannes / 30j).
                    </p>
                  )}
                </div>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {data?.dashboard_code === "TB-04" ? (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">Facultés UBMA</p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--text-primary)]">
                {String(metrics.faculties_count ?? 8)}
              </p>
            </div>
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Salles totales / Rectorat
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-blue)]">
                {String(metrics.total_rooms_count ?? 42)} /{" "}
                {String(metrics.rectorat_rooms_count ?? 2)}
              </p>
            </div>
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">Biens inventaire R7</p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-emerald)]">
                {String(metrics.total_inventory_items ?? 300)}
              </p>
            </div>
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Coût cumulé maintenance
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-[var(--text-primary)]">
                {Number(metrics.cumulative_maintenance_cost_dzd ?? 0).toLocaleString(
                  "fr-FR",
                )}{" "}
                DZD
              </p>
            </div>
          </div>

          <div className="lg-panel overflow-x-auto rounded-3xl p-5">
            <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
              <Building2 className="h-4 w-4 text-[var(--ubma-emerald)]" />
              <span>Comparatif consolidé des 8 Facultés & Salles Centrales</span>
            </h2>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--glass-border-subtle)] text-[var(--text-muted)]">
                  <th className="py-2 pe-3">Code</th>
                  <th className="py-2 pe-3">Faculté</th>
                  <th className="py-2 pe-3">Surface (m²)</th>
                  <th className="py-2 pe-3">État</th>
                  <th className="py-2">Salles gérées</th>
                </tr>
              </thead>
              <tbody>
                {(
                  (metrics.faculties as Array<{
                    faculty_code: string;
                    faculty_name: string;
                    surface_m2: number;
                    condition_state: string | null;
                    rooms_count: number;
                  }>) ?? []
                ).map((f) => (
                  <tr
                    key={f.faculty_code}
                    className="border-b border-[var(--glass-border-subtle)] last:border-0"
                  >
                    <td className="py-2.5 pe-3 font-mono font-semibold text-[var(--ubma-blue)]">
                      {f.faculty_code}
                    </td>
                    <td className="py-2.5 pe-3 font-medium text-[var(--text-primary)]">
                      {f.faculty_name}
                    </td>
                    <td className="py-2.5 pe-3 font-mono">
                      {f.surface_m2.toLocaleString("fr-FR")}
                    </td>
                    <td className="py-2.5 pe-3">{f.condition_state ?? "bon"}</td>
                    <td className="py-2.5 font-mono font-bold">{f.rooms_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {data?.dashboard_code === "TB-PUBLIC" ? (
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="lg-panel rounded-2xl p-4">
            <p className="text-xs text-[var(--text-muted)]">Salles disponibles</p>
            <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-emerald)]">
              {String(metrics.free_rooms_now ?? 0)}
            </p>
          </div>
          <div className="lg-panel rounded-2xl p-4">
            <p className="text-xs text-[var(--text-muted)]">Période académique</p>
            <p className="mt-1 font-mono text-lg font-bold text-[var(--text-primary)]">
              {String(metrics.academic_period ?? "normal")}
            </p>
          </div>
          <div className="lg-panel rounded-2xl p-4">
            <p className="text-xs text-[var(--text-muted)]">Mes séances à venir</p>
            <p className="mt-1 font-mono text-2xl font-bold text-[var(--ubma-blue)]">
              {String(metrics.own_upcoming_sessions ?? 0)}
            </p>
          </div>
        </div>
      ) : null}

      <div className="flex flex-wrap gap-3">
        <Link
          href="/reports"
          className="lg-chip inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold text-[var(--text-primary)]"
        >
          <CheckCircle2 className="h-3.5 w-3.5 text-[var(--ubma-emerald)]" />
          <span>Éditions officielles M8 (D-01..D-05)</span>
        </Link>
        <Link
          href="/maintenance"
          className="lg-chip inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold text-[var(--text-primary)]"
        >
          <Wrench className="h-3.5 w-3.5 text-[var(--ubma-amber)]" />
          <span>Maintenance & Horloge simulée</span>
        </Link>
      </div>
    </div>
  );
}
