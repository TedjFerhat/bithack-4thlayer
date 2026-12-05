"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import {
  Accessibility,
  CalendarPlus,
  Download,
  FileText,
  Monitor,
  Network,
  Pencil,
  Plus,
  Projector,
  QrCode,
  Users,
  Wind,
  Wrench,
  X,
} from "lucide-react";
import { DIPLOMA_PRESETS } from "@/config/campus-map";
import {
  downloadRoomPlanPdfApi,
  downloadRoomSheetPdfApi,
  getRoomDetailApi,
  updateRoomApi,
  type EquipmentKey,
  type PropertyUnitOut,
  type RoomDetailOut,
  type RoomOut,
  type RoomSpaceType,
} from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { formatSpaceType } from "@/lib/formatters";

const SPACE_TYPES: RoomSpaceType[] = [
  "amphitheatre",
  "td",
  "tp",
  "labo_pedagogique",
  "reunion",
  "visioconference",
  "espace_sportif",
];

const EQUIPMENT_META: {
  key: EquipmentKey;
  label: string;
  icon: typeof Projector;
}[] = [
  { key: "vp", label: "VP", icon: Projector },
  { key: "tbi", label: "TBI", icon: Monitor },
  { key: "clim", label: "Clim", icon: Wind },
  { key: "pmr", label: "PMR", icon: Accessibility },
  { key: "reseau", label: "Réseau", icon: Network },
];

interface BlocRoomDrawerProps {
  bloc: PropertyUnitOut | null;
  rooms: RoomOut[];
  canManageRooms: boolean;
  onClose: () => void;
  onAddRoom: (buildingId: string) => void;
  onEditRoom: (room: RoomOut) => void;
  onReserveRoom: (room: RoomOut) => void;
  onOpenRoomQr: (room: RoomOut) => void;
  onRoomsChanged: () => void;
}

export function BlocRoomDrawer({
  bloc,
  rooms,
  canManageRooms,
  onClose,
  onAddRoom,
  onEditRoom,
  onReserveRoom,
  onOpenRoomQr,
  onRoomsChanged,
}: BlocRoomDrawerProps) {
  const { t, locale } = useI18n();
  const [spaceType, setSpaceType] = useState("");
  const [minCap, setMinCap] = useState("");
  const [capacityMode, setCapacityMode] = useState<"normal" | "exam">("normal");
  const [eqFilter, setEqFilter] = useState<EquipmentKey[]>([]);
  const [diplomaFilter, setDiplomaFilter] = useState("");
  const [togglingId, setTogglingId] = useState<string | null>(null);
  const [detailById, setDetailById] = useState<Record<string, RoomDetailOut>>({});

  const blocRooms = useMemo(() => {
    if (!bloc) return [];
    const cap = Number(minCap);
    return rooms.filter((r) => {
      if (r.building_id !== bloc.id) return false;
      if (spaceType && r.space_type !== spaceType) return false;
      if (Number.isFinite(cap) && cap > 0) {
        const effectiveCap =
          capacityMode === "exam"
            ? (r.exam_capacity ?? Math.max(1, Math.floor(r.nominal_capacity / 2)))
            : r.max_capacity;
        if (effectiveCap < cap) return false;
      }
      for (const eq of eqFilter) {
        if (!r.equipment[eq]) return false;
      }
      if (
        diplomaFilter &&
        !(r.diploma_programs ?? []).includes(diplomaFilter)
      ) {
        return false;
      }
      return true;
    });
  }, [bloc, rooms, spaceType, minCap, eqFilter, diplomaFilter]);

  const diplomaOptions = useMemo(() => {
    const set = new Set<string>(DIPLOMA_PRESETS);
    for (const r of rooms) {
      for (const d of r.diploma_programs ?? []) {
        set.add(d);
      }
    }
    return Array.from(set);
  }, [rooms]);

  async function handleToggleStatus(room: RoomOut) {
    setTogglingId(room.id);
    try {
      await updateRoomApi(room.id, {
        status: room.status === "disponible" ? "maintenance" : "disponible",
      });
      onRoomsChanged();
    } finally {
      setTogglingId(null);
    }
  }

  return (
    <AnimatePresence>
      {bloc ? (
        <motion.aside
          key={bloc.id}
          initial={{ opacity: 0, x: 32 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: 32 }}
          transition={{ type: "spring", stiffness: 320, damping: 32 }}
          className="lg-modal flex h-full max-h-[78vh] w-full flex-col overflow-hidden rounded-3xl md:max-h-[calc(100vh-8rem)] md:w-[440px]"
        >
          <div className="flex items-center justify-between border-b border-[var(--glass-border-subtle)] px-5 py-4">
            <div>
              <p className="font-mono text-[11px] font-semibold text-[var(--ubma-emerald)]">
                {bloc.code}
              </p>
              <h2 className="text-base font-semibold text-[var(--text-primary)]">
                {bloc.name}
              </h2>
            </div>

            <div className="flex items-center gap-2">
              {canManageRooms ? (
                <button
                  type="button"
                  onClick={() => onAddRoom(bloc.id)}
                  className="inline-flex min-h-[36px] items-center gap-1 rounded-xl bg-[var(--ubma-emerald-strong)] px-3 text-xs font-semibold text-white"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>{t("addRoom").replace(/^\+\s*/, "")}</span>
                </button>
              ) : null}
              <button
                type="button"
                onClick={onClose}
                aria-label={t("cancel")}
                className="flex h-9 w-9 items-center justify-center rounded-xl text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          <div className="space-y-2.5 border-b border-[var(--glass-border-subtle)] px-5 py-3">
            <div className="grid grid-cols-2 gap-2">
              <select
                value={spaceType}
                onChange={(e) => setSpaceType(e.target.value)}
                className="min-h-[36px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-2.5 text-xs text-[var(--text-primary)]"
              >
                <option value="">{t("filterAllTypes")}</option>
                {SPACE_TYPES.map((st) => (
                  <option key={st} value={st}>
                    {formatSpaceType(st, locale)}
                  </option>
                ))}
              </select>

              <input
                type="number"
                min={1}
                value={minCap}
                onChange={(e) => setMinCap(e.target.value)}
                placeholder={capacityMode === "exam" ? "Cap. examen min" : t("minCapacity")}
                className="tabular-nums min-h-[36px] rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-2.5 text-xs text-[var(--text-primary)]"
              />
            </div>

            <div className="flex items-center justify-between gap-2 text-[11px]">
              <div className="inline-flex rounded-lg border border-[var(--glass-border-subtle)] p-0.5">
                <button
                  type="button"
                  onClick={() => setCapacityMode("normal")}
                  className={`rounded-md px-2 py-1 font-semibold ${
                    capacityMode === "normal"
                      ? "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                      : "text-[var(--text-muted)]"
                  }`}
                >
                  Capacité normale
                </button>
                <button
                  type="button"
                  onClick={() => setCapacityMode("exam")}
                  className={`rounded-md px-2 py-1 font-semibold ${
                    capacityMode === "exam"
                      ? "bg-[var(--ubma-blue-soft)] text-[var(--ubma-blue)]"
                      : "text-[var(--text-muted)]"
                  }`}
                >
                  Capacité examen (SA-04)
                </button>
              </div>
              <span className="font-mono text-[10px] text-[var(--text-muted)]">
                Dim–Jeu 07:30–18:30 (RG-05)
              </span>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {EQUIPMENT_META.map((eq) => {
                const active = eqFilter.includes(eq.key);
                const Icon = eq.icon;
                return (
                  <button
                    key={eq.key}
                    type="button"
                    onClick={() =>
                      setEqFilter((prev) =>
                        active
                          ? prev.filter((item) => item !== eq.key)
                          : [...prev, eq.key],
                      )
                    }
                    className={`lg-chip inline-flex min-h-[30px] items-center gap-1 rounded-lg px-2 text-[11px] font-medium ${
                      active
                        ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                        : "text-[var(--text-secondary)]"
                    }`}
                  >
                    <Icon className="h-3 w-3" />
                    <span>{eq.label}</span>
                  </button>
                );
              })}
            </div>

            <div className="flex flex-wrap gap-1.5">
              {diplomaOptions.map((dip) => {
                const active = diplomaFilter === dip;
                return (
                  <button
                    key={dip}
                    type="button"
                    onClick={() => setDiplomaFilter(active ? "" : dip)}
                    className={`lg-chip min-h-[28px] rounded-lg px-2.5 text-[11px] font-medium ${
                      active
                        ? "border-[var(--ubma-blue)] bg-[var(--ubma-blue-soft)] text-[var(--ubma-blue)]"
                        : "text-[var(--text-muted)]"
                    }`}
                  >
                    {dip}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex-1 space-y-2.5 overflow-y-auto p-4">
            {blocRooms.length === 0 ? (
              <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-[var(--glass-border-subtle)] p-8 text-center">
                <p className="text-xs text-[var(--text-muted)]">
                  {t("emptyBlocRooms")}
                </p>
                {canManageRooms ? (
                  <button
                    type="button"
                    onClick={() => onAddRoom(bloc.id)}
                    className="min-h-[38px] rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-xs font-semibold text-white"
                  >
                    {t("addRoom")}
                  </button>
                ) : null}
              </div>
            ) : (
              blocRooms.map((room) => {
                const isMaint = room.status === "maintenance";
                return (
                  <article
                    key={room.id}
                    className="lg-chip space-y-2.5 rounded-2xl p-3.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span className="font-mono text-xs font-bold text-[var(--ubma-blue)]">
                            {room.code}
                          </span>
                          <span className="rounded bg-[var(--glass-fill)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--text-muted)]">
                            {formatSpaceType(room.space_type, locale)}
                          </span>
                        </div>
                        <p className="truncate text-sm font-semibold text-[var(--text-primary)]">
                          {room.name}
                        </p>
                      </div>

                      <button
                        type="button"
                        disabled={!canManageRooms || togglingId === room.id}
                        onClick={() => handleToggleStatus(room)}
                        className={`shrink-0 rounded-lg px-2 py-1 text-[10px] font-semibold ${
                          isMaint
                            ? "bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]"
                            : "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                        }`}
                      >
                        {isMaint
                          ? t("statusMaintenance")
                          : t("statusAvailable")}
                      </button>
                    </div>

                    <div className="tabular-nums flex flex-wrap items-center gap-3 text-xs text-[var(--text-secondary)]">
                      <span className="inline-flex items-center gap-1">
                        <Users className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                        {room.nominal_capacity}/{room.max_capacity} · Ex:{" "}
                        {room.exam_capacity ?? Math.max(1, Math.floor(room.nominal_capacity / 2))}
                      </span>
                      <span>
                        {t("floorLabel")} {room.floor_level}
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          if (detailById[room.id]) return;
                          void getRoomDetailApi(room.id).then((d) =>
                            setDetailById((prev) => ({ ...prev, [room.id]: d })),
                          );
                        }}
                        className="font-mono text-[10px] font-semibold text-[var(--ubma-blue)] hover:underline"
                      >
                        {detailById[room.id]
                          ? `R7: ${detailById[room.id].inventory_count ?? 0} · Maint: ${Number(detailById[room.id].maintenance_cost_total ?? 0).toLocaleString("fr-FR")} DZD`
                          : "Détails R7/MA-07"}
                      </button>
                    </div>

                    {(room.diploma_programs ?? []).length > 0 ? (
                      <div className="flex flex-wrap gap-1">
                        {room.diploma_programs.map((dip) => (
                          <span
                            key={dip}
                            className="rounded-md bg-[var(--ubma-blue-soft)] px-2 py-0.5 text-[10px] font-medium text-[var(--ubma-blue)]"
                          >
                            {dip}
                          </span>
                        ))}
                      </div>
                    ) : null}

                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      <button
                        type="button"
                        disabled={isMaint}
                        onClick={() => onReserveRoom(room)}
                        className="inline-flex min-h-[34px] flex-1 items-center justify-center gap-1 rounded-xl bg-[var(--ubma-emerald-strong)] px-3 text-xs font-semibold text-white disabled:opacity-45"
                      >
                        <CalendarPlus className="h-3.5 w-3.5" />
                        <span>{t("reserveBtn")}</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => onOpenRoomQr(room)}
                        className="lg-chip inline-flex min-h-[34px] items-center gap-1 rounded-xl px-2.5 text-xs font-semibold text-[var(--ubma-blue)]"
                      >
                        <QrCode className="h-3.5 w-3.5" />
                        <span>{t("qrRoomBtn")}</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => void downloadRoomSheetPdfApi(room.id, room.code)}
                        className="lg-chip inline-flex min-h-[34px] items-center gap-1 rounded-xl px-2.5 text-xs font-semibold text-[var(--text-primary)]"
                      >
                        <FileText className="h-3.5 w-3.5 text-[var(--ubma-emerald)]" />
                        <span>D-01</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => void downloadRoomPlanPdfApi(room.id, room.code)}
                        className="lg-chip inline-flex min-h-[34px] items-center gap-1 rounded-xl px-2.5 text-xs font-semibold text-[var(--text-primary)]"
                      >
                        <Download className="h-3.5 w-3.5 text-[var(--ubma-blue)]" />
                        <span>D-02</span>
                      </button>

                      <Link
                        href={`/maintenance?room=${room.id}`}
                        className="lg-chip inline-flex min-h-[34px] items-center gap-1 rounded-xl px-2.5 text-xs font-medium text-[var(--ubma-crimson)]"
                      >
                        <Wrench className="h-3.5 w-3.5" />
                        <span>{t("reportFault")}</span>
                      </Link>

                      {canManageRooms ? (
                        <button
                          type="button"
                          onClick={() => onEditRoom(room)}
                          aria-label={t("editRoom")}
                          className="lg-chip flex h-[34px] w-[34px] items-center justify-center rounded-xl text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
                      ) : null}
                    </div>
                  </article>
                );
              })
            )}
          </div>
        </motion.aside>
      ) : null}
    </AnimatePresence>
  );
}
