"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  BarChart3,
  Building2,
  Download,
  FileSpreadsheet,
  FileText,
  ShieldAlert,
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
  getOccupancyReportApi,
  searchRoomsApi,
  type AnnualStateReportResponse,
  type HeritageUnitNode,
  type OccupancyReportResponse,
  type RoomOut,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatSpaceType } from "@/lib/formatters";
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
            {node.cumulative_maintenance_cost_dzd ?? "0.00"} DZD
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
  const { t, locale } = useI18n();

  const allowed = hasAnyRole(["N1", "N2", "N3", "ADMIN"]);
  const canAnnualPdf = hasAnyRole(["N2", "N3", "ADMIN"]);

  const [month, setMonth] = useState("2026-12");
  const [occupancy, setOccupancy] = useState<OccupancyReportResponse | null>(
    null,
  );
  const [tree, setTree] = useState<HeritageUnitNode[]>([]);
  const [annual, setAnnual] = useState<AnnualStateReportResponse | null>(null);
  const [rooms, setRooms] = useState<RoomOut[]>([]);
  const [selectedRoomId, setSelectedRoomId] = useState("");

  const loadReports = useCallback(async () => {
    if (!allowed) return;
    try {
      const [occ, heritage, roomsRes] = await Promise.all([
        getOccupancyReportApi(month),
        getHeritageTreeApi(),
        searchRoomsApi({}),
      ]);
      setOccupancy(occ);
      setTree(heritage ?? []);
      setRooms(roomsRes.data.items);
      if (!selectedRoomId && roomsRes.data.items.length > 0) {
        setSelectedRoomId(roomsRes.data.items[0].id);
      }
      if (canAnnualPdf) {
        const year = Number(month.slice(0, 4)) || 2026;
        const ann = await getAnnualStateReportApi(year);
        setAnnual(ann);
      }
    } catch {
      return;
    }
  }, [allowed, canAnnualPdf, month]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadReports();
    });
  }, [loadReports]);

  const peakHistogram = useMemo(
    () => occupancy?.peak_hours_histogram ?? [],
    [occupancy],
  );

  const maxPeak = useMemo(() => {
    if (peakHistogram.length === 0) return 1;
    return Math.max(
      1,
      ...peakHistogram.map((p) => Number(p.confirmed_slots ?? 0)),
    );
  }, [peakHistogram]);

  const totalBookedHours = useMemo(() => {
    if (!occupancy) return 0;
    if (typeof occupancy.total_booked_hours === "number") {
      return occupancy.total_booked_hours;
    }
    return (occupancy.rooms ?? []).reduce(
      (acc, r) => acc + Number(r.booked_hours ?? 0),
      0,
    );
  }, [occupancy]);

  if (!allowed) {
    return (
      <div className="lg-panel flex items-center gap-3 rounded-2xl border border-[var(--ubma-crimson)] p-6 text-sm text-[var(--ubma-crimson)]">
        <ShieldAlert className="h-5 w-5 shrink-0" />
        <span>{t("arbitrageDenied")}</span>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl font-bold tracking-tight text-[var(--text-primary)]">
            {t("navReports")}
          </h1>
          <p className="text-xs text-[var(--text-secondary)]">
            UBMAsys · M7 Occupation & M8 Patrimoine
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="month"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
            className="tabular-nums min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs text-[var(--text-primary)]"
          />

          <button
            type="button"
            onClick={() =>
              void downloadReportBlobApi(
                `/reports/occupancy?month=${encodeURIComponent(month)}&format=csv`,
                `ubmasys-occupancy-${month}.csv`,
              )
            }
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl bg-[var(--ubma-emerald-strong)] px-3.5 text-xs font-semibold text-white"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" />
            <span>{t("reportsExportCsv")}</span>
          </button>

          <button
            type="button"
            onClick={() =>
              void downloadReportBlobApi(
                `/reports/occupancy?month=${encodeURIComponent(month)}&format=pdf`,
                `ubmasys-occupancy-${month}.pdf`,
              )
            }
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl bg-[var(--ubma-blue-strong)] px-3.5 text-xs font-semibold text-white"
          >
            <FileText className="h-3.5 w-3.5" />
            <span>{t("reportsExportPdf")}</span>
          </button>

          {canAnnualPdf ? (
            <button
              type="button"
              onClick={() => {
                const year = Number(month.slice(0, 4)) || 2026;
                void downloadReportBlobApi(
                  `/reports/annual-state?year=${year}&format=pdf`,
                  `ubmasys-annual-state-${year}.pdf`,
                );
              }}
              className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl bg-[var(--ubma-gold-strong)] px-3.5 text-xs font-semibold text-white"
            >
              <Download className="h-3.5 w-3.5" />
              <span>{t("reportsAnnualPdf")}</span>
            </button>
          ) : null}
        </div>
      </div>

      <section className="lg-panel flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedRoomId}
            onChange={(e) => setSelectedRoomId(e.target.value)}
            className="min-h-[36px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs"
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
            onClick={() => {
              const room = rooms.find((r) => r.id === selectedRoomId);
              if (room) void downloadRoomSheetPdfApi(room.id, room.code);
            }}
            className="lg-chip min-h-[36px] rounded-xl px-3 text-xs font-semibold"
          >
            D-01 Fiche Salle PDF
          </button>
          <button
            type="button"
            disabled={!selectedRoomId}
            onClick={() => {
              const room = rooms.find((r) => r.id === selectedRoomId);
              if (room) void downloadRoomPlanPdfApi(room.id, room.code);
            }}
            className="lg-chip min-h-[36px] rounded-xl px-3 text-xs font-semibold"
          >
            D-02 Planning Hebdo PDF
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void downloadInventoryPdfApi()}
            className="lg-chip min-h-[36px] rounded-xl px-3 text-xs font-semibold"
          >
            D-03 Inventaire PDF
          </button>
          <button
            type="button"
            onClick={() => void downloadInventoryCsvApi()}
            className="lg-chip min-h-[36px] rounded-xl px-3 text-xs font-semibold"
          >
            D-03 Inventaire CSV
          </button>
          <button
            type="button"
            onClick={() => void downloadAttributionsPdfApi("2025-S2")}
            className="lg-chip min-h-[36px] rounded-xl px-3 text-xs font-semibold"
          >
            D-05 Attributions PDF
          </button>
        </div>
      </section>

      {occupancy ? (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                {t("navRooms")}
              </p>
              <p className="tabular-nums font-display mt-1 text-2xl font-bold text-[var(--text-primary)]">
                {Number(occupancy.total_rooms ?? 0)}
              </p>
            </div>
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Taux Réservé vs Réel (D-04 · RG-11)
              </p>
              <p className="tabular-nums font-display mt-1 text-2xl font-bold text-[var(--ubma-emerald)]">
                {Number(occupancy.average_occupancy_pct ?? 0).toFixed(1)}% /{" "}
                {Number(occupancy.real_occupancy_pct ?? occupancy.average_occupancy_pct ?? 0).toFixed(1)}%
              </p>
            </div>
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                Heures réservées / réelles
              </p>
              <p className="tabular-nums font-display mt-1 text-2xl font-bold text-[var(--ubma-blue)]">
                {Number(totalBookedHours ?? 0).toFixed(1)}h /{" "}
                {Number(occupancy.total_real_occupied_hours ?? totalBookedHours ?? 0).toFixed(1)}h
              </p>
            </div>
            <div className="lg-panel rounded-2xl p-4">
              <p className="text-xs text-[var(--text-muted)]">
                {t("reportsGhostRooms")}
              </p>
              <p className="tabular-nums font-display mt-1 text-2xl font-bold text-[var(--ubma-gold)]">
                {(occupancy.ghost_rooms ?? []).length}
              </p>
            </div>
          </div>

          <section className="lg-panel space-y-4 rounded-2xl p-5">
            <div className="flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-[var(--ubma-blue)]" />
              <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
                {t("reportsPeakHours")}
              </h2>
            </div>

            <div className="grid grid-cols-5 gap-2 sm:grid-cols-10">
              {peakHistogram.map((bar) => {
                const slots = Number(bar.confirmed_slots ?? 0);
                const heightPct = Math.round((slots / maxPeak) * 100);
                return (
                  <div
                    key={bar.hour}
                    className="flex flex-col items-center gap-1.5"
                  >
                    <div className="flex h-28 w-full items-end rounded-xl border border-[var(--glass-border-subtle)] p-1">
                      <div
                        style={{ height: `${slots > 0 ? Math.max(8, heightPct) : 4}%` }}
                        className={`w-full rounded-lg ${
                          slots > 0
                            ? "bg-[var(--ubma-blue)]"
                            : "bg-[var(--glass-chip-fill)]"
                        }`}
                      />
                    </div>
                    <span className="tabular-nums font-mono text-[10px] text-[var(--text-muted)]">
                      {bar.hour}
                    </span>
                  </div>
                );
              })}
            </div>
          </section>

          {(occupancy.rooms ?? []).length > 0 ? (
            <section className="lg-panel divide-y divide-[var(--glass-border-subtle)] overflow-hidden rounded-2xl">
              {(occupancy.rooms ?? []).map((r) => (
                <div
                  key={r.room_id}
                  className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold text-[var(--ubma-blue)]">
                      {r.room_code}
                    </span>
                    <span className="text-[var(--text-primary)]">
                      {r.room_name}
                    </span>
                    <span className="text-[var(--text-muted)]">
                      ({formatSpaceType(r.space_type, locale)})
                    </span>
                  </div>
                  <div className="tabular-nums flex items-center gap-4 font-mono">
                    <span className="text-[var(--text-secondary)]">
                      {Number(r.booked_hours ?? 0).toFixed(1)} h
                    </span>
                    <span className="font-bold text-[var(--ubma-emerald)]">
                      {Number(r.occupancy_rate_pct ?? 0).toFixed(1)}%
                    </span>
                  </div>
                </div>
              ))}
            </section>
          ) : null}
        </>
      ) : null}

      <section className="lg-panel space-y-3 rounded-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
            {t("reportsHeritageTree")}
          </h2>
          {annual ? (
            <span className="tabular-nums font-mono text-xs text-[var(--ubma-gold)]">
              Budget annuel: {annual.estimated_annual_budget_dzd ?? "0.00"} DZD
            </span>
          ) : null}
        </div>
        <div className="divide-y divide-[var(--glass-border-subtle)]">
          {tree.map((node) => (
            <TreeBranch key={node.id} node={node} />
          ))}
        </div>
      </section>
    </div>
  );
}
