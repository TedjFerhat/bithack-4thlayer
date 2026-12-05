"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  BarChart3,
  Building2,
  Download,
  FileSpreadsheet,
  FileText,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import {
  downloadAttributionsPdfApi,
  downloadInventoryCsvApi,
  downloadInventoryPdfApi,
  downloadReportBlobApi,
  downloadRoomPlanPdfApi,
  downloadRoomSheetPdfApi,
  getAnnualStateReportApi,
  getHeritageTreeApi,
  getReportsAnalyticsApi,
  searchRoomsApi,
  type AnnualStateReportResponse,
  type HeritageUnitNode,
  type ReportsAnalyticsResponse,
  type ReservationUsageType,
  type RoomOut,
  type RoomSpaceType,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatSpaceType, formatUsageType } from "@/lib/formatters";
import { useI18n } from "@/lib/i18n";

function TreeBranch({
  node,
  depth = 0,
}: {
  node: HeritageUnitNode;
  depth?: number;
}) {
  return (
    <div
      className={
        depth > 0
          ? "ms-4 border-s border-[var(--glass-border-subtle)] ps-3"
          : ""
      }
    >
      <div className="flex flex-wrap items-center justify-between gap-2 py-2 text-xs">
        <div className="flex items-center gap-2">
          <Building2 className="h-3.5 w-3.5 text-[var(--ubma-blue)]" />
          <span className="font-mono font-bold text-[var(--text-primary)]">
            {node.code}
          </span>
          <span className="text-[var(--text-secondary)]">{node.name}</span>
        </div>
        <div className="tabular-nums flex items-center gap-3 font-mono text-[11px] text-[var(--text-muted)]">
          <span>{Number(node.rooms_count ?? 0)} salles</span>
          <span className="text-[var(--ubma-gold)]">
            {Number(node.cumulative_maintenance_cost_dzd ?? 0).toLocaleString(
              "fr-FR",
            )}{" "}
            DZD
          </span>
        </div>
      </div>
      {(node.children ?? []).map((child) => (
        <TreeBranch key={child.id} node={child} depth={depth + 1} />
      ))}
    </div>
  );
}

export default function ReportsPage() {
  const { hasAnyRole } = useAuth();
  const { locale } = useI18n();

  const allowed = hasAnyRole(["N1", "N2", "N3", "ADMIN"]);
  const canAnnualPdf = hasAnyRole(["N2", "N3", "ADMIN"]);

  const [month, setMonth] = useState("2026-12");
  const [analytics, setAnalytics] = useState<ReportsAnalyticsResponse | null>(
    null,
  );
  const [tree, setTree] = useState<HeritageUnitNode[]>([]);
  const [annual, setAnnual] = useState<AnnualStateReportResponse | null>(null);
  const [rooms, setRooms] = useState<RoomOut[]>([]);
  const [selectedRoomId, setSelectedRoomId] = useState("");
  const [semester, setSemester] = useState("2026-S1");

  const loadReports = useCallback(async () => {
    if (!allowed) return;
    try {
      const [ana, heritage, roomsRes] = await Promise.all([
        getReportsAnalyticsApi(month),
        getHeritageTreeApi(),
        searchRoomsApi({}),
      ]);
      setAnalytics(ana);
      setTree(heritage);
      setRooms(roomsRes.data.items);
      if (roomsRes.data.items.length > 0 && !selectedRoomId) {
        setSelectedRoomId(roomsRes.data.items[0].id);
      }
      if (canAnnualPdf) {
        const ann = await getAnnualStateReportApi(2026);
        setAnnual(ann);
      }
    } catch {
      return;
    }
  }, [allowed, month, canAnnualPdf, selectedRoomId]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadReports();
    });
  }, [loadReports]);

  if (!allowed) {
    return (
      <div className="lg-panel flex items-center gap-3 rounded-2xl border border-[var(--ubma-crimson)] p-6 text-sm text-[var(--ubma-crimson)]">
        <ShieldAlert className="h-5 w-5 shrink-0" />
        <span>Accès réservé aux profils N1, N2, N3 et ADMIN.</span>
      </div>
    );
  }

  const selectedRoomCode =
    rooms.find((r) => r.id === selectedRoomId)?.code ?? "SALLE";
  const maxPeak = Math.max(
    1,
    ...(analytics?.peak_hours ?? []).map((p) => p.confirmed_slots),
  );

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl font-bold tracking-tight text-[var(--text-primary)]">
            Rapports
          </h1>
          <p className="text-xs text-[var(--text-secondary)]">
            Analytique institutionnelle temps réel &amp; Centre d&apos;exportation officiel M8 (D-01 à D-05)
          </p>
        </div>

        <div className="flex items-center gap-2">
          <input
            type="month"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
            className="tabular-nums min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-white px-3 text-xs text-[var(--text-primary)]"
          />
          <select
            value={semester}
            onChange={(e) => setSemester(e.target.value)}
            className="min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-white px-3 text-xs text-[var(--text-primary)]"
          >
            <option value="2026-S1">2026-S1</option>
            <option value="2025-S2">2025-S2</option>
          </select>
        </div>
      </header>

      <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <div className="lg-panel rounded-2xl p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-muted)]">
            Occupation réservée
          </p>
          <p className="tabular-nums mt-1 font-mono text-2xl font-bold text-[var(--ubma-blue)]">
            {(analytics?.reserved_occupancy_pct ?? 0).toFixed(1)}%
          </p>
        </div>
        <div className="lg-panel rounded-2xl p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-muted)]">
            Occupation réelle (RG-11)
          </p>
          <p className="tabular-nums mt-1 font-mono text-2xl font-bold text-[var(--ubma-emerald)]">
            {(analytics?.real_occupancy_pct ?? 0).toFixed(1)}%
          </p>
        </div>
        <div className="lg-panel rounded-2xl p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-muted)]">
            Écart No-Show
          </p>
          <p className="tabular-nums mt-1 font-mono text-2xl font-bold text-[var(--ubma-crimson)]">
            {(analytics?.no_show_gap_pct ?? 0).toFixed(1)}%
          </p>
          <p className="mt-0.5 text-[10px] text-[var(--text-muted)]">
            {analytics?.r2_unopened_count ?? 0} séances R2 sans appel
          </p>
        </div>
        <div className="lg-panel rounded-2xl p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-muted)]">
            Heures réservées
          </p>
          <p className="tabular-nums mt-1 font-mono text-2xl font-bold text-[var(--text-primary)]">
            {(analytics?.total_booked_hours ?? 0).toFixed(0)}h
          </p>
        </div>
        <div className="lg-panel rounded-2xl p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-muted)]">
            Respect SLA
          </p>
          <p className="tabular-nums mt-1 font-mono text-2xl font-bold text-[var(--ubma-emerald)]">
            {(analytics?.sla_compliance_pct ?? 100).toFixed(1)}%
          </p>
        </div>
        <div className="lg-panel rounded-2xl p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-muted)]">
            Coût maintenance
          </p>
          <p className="tabular-nums mt-1 font-mono text-xl font-bold text-[var(--ubma-gold)]">
            {Math.round(
              analytics?.cumulative_maintenance_cost_dzd ?? 0,
            ).toLocaleString("fr-FR")}{" "}
            DZD
          </p>
        </div>
      </section>

      <section className="lg-panel space-y-4 rounded-2xl p-5">
        <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
          Analyse comparative par Bloc (Bloc H vs Bloc J vs Bloc K)
        </h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {(analytics?.blocs ?? []).map((b) => (
            <div
              key={b.code}
              className="space-y-3 rounded-xl border border-[var(--glass-border-subtle)] bg-slate-50/70 p-4"
            >
              <div className="flex items-center justify-between">
                <span className="font-display text-sm font-bold text-[var(--text-primary)]">
                  {b.name}
                </span>
                <span className="rounded bg-white px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-600">
                  {b.rooms_count} salles
                </span>
              </div>
              <div className="grid grid-cols-3 gap-2 text-center font-mono text-[11px]">
                <div className="rounded-lg bg-white p-2">
                  <p className="text-[var(--text-muted)]">Places</p>
                  <p className="font-bold text-[var(--text-primary)]">
                    {b.normal_seats}
                  </p>
                </div>
                <div className="rounded-lg bg-white p-2">
                  <p className="text-[var(--text-muted)]">Examen</p>
                  <p className="font-bold text-[var(--ubma-blue)]">
                    {b.exam_seats}
                  </p>
                </div>
                <div className="rounded-lg bg-white p-2">
                  <p className="text-[var(--text-muted)]">Pannes</p>
                  <p className="font-bold text-[var(--ubma-crimson)]">
                    {b.open_tickets}
                  </p>
                </div>
              </div>
              <div className="space-y-1.5 text-xs">
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-[var(--text-secondary)]">Réservé</span>
                  <span className="font-bold text-[var(--ubma-blue)]">
                    {b.reserved_occupancy_pct.toFixed(1)}%
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full rounded-full bg-[var(--ubma-blue)]"
                    style={{
                      width: `${Math.min(100, Math.max(2, b.reserved_occupancy_pct))}%`,
                    }}
                  />
                </div>
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-[var(--text-secondary)]">Réel (RG-11)</span>
                  <span className="font-bold text-[var(--ubma-emerald)]">
                    {b.real_occupancy_pct.toFixed(1)}%
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full rounded-full bg-[var(--ubma-emerald)]"
                    style={{
                      width: `${Math.min(100, Math.max(2, b.real_occupancy_pct))}%`,
                    }}
                  />
                </div>
              </div>
            </div>
          ))}
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="lg-panel space-y-3 rounded-2xl p-5">
          <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
            Répartition par Type d&apos;Espace
          </h2>
          <div className="space-y-2.5">
            {(analytics?.space_types ?? []).map((st) => (
              <div
                key={st.key}
                className="flex items-center justify-between rounded-xl border border-[var(--glass-border-subtle)] bg-slate-50/70 px-3.5 py-2.5 text-xs"
              >
                <span className="font-semibold text-[var(--text-primary)]">
                  {formatSpaceType(st.key as RoomSpaceType, locale)}
                </span>
                <div className="tabular-nums flex items-center gap-3 font-mono">
                  <span className="text-[var(--text-secondary)]">
                    {st.count} locaux
                  </span>
                  <span className="rounded bg-[var(--ubma-blue-soft)] px-2 py-0.5 font-bold text-[var(--ubma-blue)]">
                    {st.hours.toFixed(1)}h
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="lg-panel space-y-3 rounded-2xl p-5">
          <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
            Répartition par Usage
          </h2>
          <div className="space-y-2.5">
            {(analytics?.usage_types ?? []).map((ut) => (
              <div
                key={ut.key}
                className="flex items-center justify-between rounded-xl border border-[var(--glass-border-subtle)] bg-slate-50/70 px-3.5 py-2.5 text-xs"
              >
                <span className="font-semibold text-[var(--text-primary)]">
                  {formatUsageType(ut.key as ReservationUsageType, locale)}
                </span>
                <div className="tabular-nums flex items-center gap-3 font-mono">
                  <span className="text-[var(--text-secondary)]">
                    {ut.count} séances
                  </span>
                  <span className="rounded bg-[var(--ubma-emerald-soft)] px-2 py-0.5 font-bold text-[var(--ubma-emerald)]">
                    {ut.hours.toFixed(1)}h
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="lg-panel space-y-3 rounded-2xl p-5">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-[var(--ubma-emerald)]" />
          <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
            Heures de Pointe (08:00–18:00)
          </h2>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-5 lg:grid-cols-11">
          {(analytics?.peak_hours ?? []).map((bucket) => {
            const hPct = Math.max(
              8,
              Math.round((bucket.confirmed_slots / maxPeak) * 100),
            );
            return (
              <div
                key={bucket.hour}
                className="flex flex-col items-center gap-1.5 rounded-xl border border-[var(--glass-border-subtle)] bg-slate-50/70 p-2.5"
              >
                <div className="flex h-20 w-full items-end justify-center">
                  <div
                    className="w-5 rounded-t-md bg-[var(--ubma-emerald)] transition-all"
                    style={{ height: `${hPct}%` }}
                  />
                </div>
                <span className="tabular-nums font-mono text-xs font-bold text-[var(--text-primary)]">
                  {bucket.confirmed_slots}
                </span>
                <span className="font-mono text-[10px] text-[var(--text-muted)]">
                  {bucket.hour}
                </span>
              </div>
            );
          })}
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="lg-panel space-y-3 rounded-2xl p-5">
          <div className="flex items-center gap-2">
            <TrendingUp className="h-4 w-4 text-[var(--ubma-emerald)]" />
            <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
              Top 5 Salles les Plus Sollicitées
            </h2>
          </div>
          <div className="divide-y divide-[var(--glass-border-subtle)]">
            {(analytics?.top_rooms ?? []).map((r) => (
              <div
                key={r.room_id}
                className="flex items-center justify-between py-2.5 text-xs"
              >
                <div>
                  <span className="font-mono font-bold text-[var(--text-primary)]">
                    {r.code}
                  </span>{" "}
                  <span className="text-[var(--text-secondary)]">
                    · {r.name}
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="tabular-nums font-mono font-bold text-[var(--ubma-emerald)]">
                    {r.occupancy_pct.toFixed(1)}%
                  </span>
                  <Link
                    href="/calendar"
                    className="text-[11px] font-semibold text-[var(--ubma-blue)] hover:underline"
                  >
                    Planning
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="lg-panel space-y-3 rounded-2xl p-5">
          <div className="flex items-center gap-2">
            <TrendingDown className="h-4 w-4 text-[var(--ubma-gold)]" />
            <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
              Top 5 Salles Sous-Utilisées
            </h2>
          </div>
          <div className="divide-y divide-[var(--glass-border-subtle)]">
            {(analytics?.bottom_rooms ?? []).map((r) => (
              <div
                key={r.room_id}
                className="flex items-center justify-between py-2.5 text-xs"
              >
                <div>
                  <span className="font-mono font-bold text-[var(--text-primary)]">
                    {r.code}
                  </span>{" "}
                  <span className="text-[var(--text-secondary)]">
                    · {r.name}
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="tabular-nums font-mono font-bold text-[var(--ubma-gold)]">
                    {r.occupancy_pct.toFixed(1)}%
                  </span>
                  <Link
                    href="/reservations"
                    className="text-[11px] font-semibold text-[var(--ubma-blue)] hover:underline"
                  >
                    Réserver
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="lg-panel space-y-4 rounded-2xl p-5">
        <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
          Centre d&apos;Exportation — 5 Rapports Officiels M8 (D-01 à D-05)
        </h2>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          <div className="space-y-2.5 rounded-xl border border-[var(--glass-border-subtle)] bg-slate-50/70 p-4">
            <p className="text-xs font-bold text-[var(--text-primary)]">
              D-01 · Fiche Salle Complète (PDF)
            </p>
            <select
              value={selectedRoomId}
              onChange={(e) => setSelectedRoomId(e.target.value)}
              className="min-h-[36px] w-full rounded-lg border border-[var(--glass-border-subtle)] bg-white px-2.5 text-xs"
            >
              {rooms.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.code} — {r.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!selectedRoomId}
              onClick={() =>
                void downloadRoomSheetPdfApi(selectedRoomId, selectedRoomCode)
              }
              className="inline-flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-lg bg-[var(--ubma-emerald-strong)] px-3 text-xs font-semibold text-white disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              Télécharger Fiche Salle PDF
            </button>
          </div>

          <div className="flex flex-col justify-between space-y-2.5 rounded-xl border border-[var(--glass-border-subtle)] bg-slate-50/70 p-4">
            <div>
              <p className="text-xs font-bold text-[var(--text-primary)]">
                D-02 · Plan Hebdomadaire Salle (PDF)
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-muted)]">
                Planning hebdomadaire synchronisé R2 pour la salle sélectionnée.
              </p>
            </div>
            <button
              type="button"
              disabled={!selectedRoomId}
              onClick={() =>
                void downloadRoomPlanPdfApi(
                  selectedRoomId,
                  selectedRoomCode,
                  month,
                )
              }
              className="inline-flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-lg bg-[var(--ubma-blue-strong)] px-3 text-xs font-semibold text-white disabled:opacity-50"
            >
              <FileText className="h-3.5 w-3.5" />
              Télécharger Plan Hebdo PDF
            </button>
          </div>

          <div className="flex flex-col justify-between space-y-2.5 rounded-xl border border-[var(--glass-border-subtle)] bg-slate-50/70 p-4">
            <div>
              <p className="text-xs font-bold text-[var(--text-primary)]">
                D-03 · Inventaire R7 (PDF / CSV)
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-muted)]">
                Registre du mobilier et équipements par local.
              </p>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void downloadInventoryPdfApi()}
                className="inline-flex min-h-[36px] flex-1 items-center justify-center gap-1 rounded-lg bg-[var(--ubma-crimson-strong)] px-2.5 text-xs font-semibold text-white"
              >
                <FileText className="h-3.5 w-3.5" />
                PDF
              </button>
              <button
                type="button"
                onClick={() => void downloadInventoryCsvApi()}
                className="inline-flex min-h-[36px] flex-1 items-center justify-center gap-1 rounded-lg border border-[var(--glass-border-subtle)] bg-white px-2.5 text-xs font-semibold text-[var(--text-primary)]"
              >
                <FileSpreadsheet className="h-3.5 w-3.5" />
                CSV
              </button>
            </div>
          </div>

          <div className="flex flex-col justify-between space-y-2.5 rounded-xl border border-[var(--glass-border-subtle)] bg-slate-50/70 p-4">
            <div>
              <p className="text-xs font-bold text-[var(--text-primary)]">
                D-04 · Rapport Mensuel d&apos;Occupation ({month})
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-muted)]">
                Taux réservé vs réel, heures de pointe et salles sous-utilisées.
              </p>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() =>
                  void downloadReportBlobApi(
                    `/reports/occupancy?month=${encodeURIComponent(month)}&format=pdf`,
                    `occupation-${month}.pdf`,
                  )
                }
                className="inline-flex min-h-[36px] flex-1 items-center justify-center gap-1 rounded-lg bg-[var(--ubma-crimson-strong)] px-2.5 text-xs font-semibold text-white"
              >
                <FileText className="h-3.5 w-3.5" />
                PDF
              </button>
              <button
                type="button"
                onClick={() =>
                  void downloadReportBlobApi(
                    `/reports/occupancy?month=${encodeURIComponent(month)}&format=csv`,
                    `occupation-${month}.csv`,
                  )
                }
                className="inline-flex min-h-[36px] flex-1 items-center justify-center gap-1 rounded-lg border border-[var(--glass-border-subtle)] bg-white px-2.5 text-xs font-semibold text-[var(--text-primary)]"
              >
                <FileSpreadsheet className="h-3.5 w-3.5" />
                CSV
              </button>
            </div>
          </div>

          <div className="flex flex-col justify-between space-y-2.5 rounded-xl border border-[var(--glass-border-subtle)] bg-slate-50/70 p-4">
            <div>
              <p className="text-xs font-bold text-[var(--text-primary)]">
                D-05 · Tableau d&apos;Attribution ({semester})
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-muted)]">
                Attribution semestrielle des salles &amp; amphis partagés.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void downloadAttributionsPdfApi(semester)}
              className="inline-flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-lg bg-[var(--ubma-gold-strong)] px-3 text-xs font-semibold text-white"
            >
              <Download className="h-3.5 w-3.5" />
              Télécharger Attribution PDF
            </button>
          </div>

          {canAnnualPdf ? (
            <div className="flex flex-col justify-between space-y-2.5 rounded-xl border border-[var(--glass-border-subtle)] bg-slate-50/70 p-4">
              <div>
                <p className="text-xs font-bold text-[var(--text-primary)]">
                  État Annuel du Patrimoine (2026)
                </p>
                <p className="mt-1 text-[11px] text-[var(--text-muted)]">
                  {annual
                    ? `${annual.total_rooms ?? 0} locaux · ${Number(annual.estimated_annual_budget_dzd ?? 0).toLocaleString("fr-FR")} DZD`
                    : "Diagnostic & travaux prioritaires"}
                </p>
              </div>
              <button
                type="button"
                onClick={() =>
                  void downloadReportBlobApi(
                    "/reports/annual-state?year=2026&format=pdf",
                    "etat-patrimoine-2026.pdf",
                  )
                }
                className="inline-flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-lg bg-[var(--ubma-emerald-strong)] px-3 text-xs font-semibold text-white"
              >
                <Download className="h-3.5 w-3.5" />
                Télécharger État Annuel PDF
              </button>
            </div>
          ) : null}
        </div>
      </section>

      <section className="lg-panel rounded-2xl p-5">
        <h2 className="font-display mb-3 text-sm font-bold text-[var(--text-primary)]">
          Arborescence Patrimoine (SA-01)
        </h2>
        {tree.length === 0 ? (
          <p className="text-xs text-[var(--text-muted)]">Chargement…</p>
        ) : (
          <div className="divide-y divide-[var(--glass-border-subtle)]">
            {tree.map((unit) => (
              <TreeBranch key={unit.id} node={unit} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
