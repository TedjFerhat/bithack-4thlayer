"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Plus, X } from "lucide-react";
import { DIPLOMA_PRESETS } from "@/config/campus-map";
import {
  ApiError,
  createRoomApi,
  updateRoomApi,
  type EquipmentKey,
  type PropertyUnitOut,
  type RoomOut,
  type RoomSpaceType,
  type RoomStatus,
} from "@/lib/api";
import { useI18n } from "@/lib/i18n";

const SPACE_TYPES: { value: RoomSpaceType; label: string }[] = [
  { value: "amphitheatre", label: "Amphithéâtre" },
  { value: "td", label: "Salle TD" },
  { value: "tp", label: "Salle TP" },
  { value: "labo_pedagogique", label: "Labo pédagogique" },
  { value: "reunion", label: "Salle réunion" },
  { value: "visioconference", label: "Visioconférence" },
  { value: "espace_sportif", label: "Espace sportif" },
];

const EQUIPMENT_OPTIONS: { key: EquipmentKey; label: string }[] = [
  { key: "vp", label: "Vidéoprojecteur (VP)" },
  { key: "tbi", label: "TBI" },
  { key: "clim", label: "Climatisation" },
  { key: "pmr", label: "Accès PMR" },
  { key: "reseau", label: "Réseau / Fibre" },
];

interface RoomFormModalProps {
  open: boolean;
  buildings: PropertyUnitOut[];
  initialBuildingId?: string;
  editRoom?: RoomOut | null;
  onClose: () => void;
  onSaved: () => void;
}

export function RoomFormModal({
  open,
  buildings,
  initialBuildingId,
  editRoom,
  onClose,
  onSaved,
}: RoomFormModalProps) {
  const { t } = useI18n();
  const [buildingId, setBuildingId] = useState("");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [floorLevel, setFloorLevel] = useState(0);
  const [spaceType, setSpaceType] = useState<RoomSpaceType>("td");
  const [nominalCapacity, setNominalCapacity] = useState(30);
  const [maxCapacity, setMaxCapacity] = useState(35);
  const [equipment, setEquipment] = useState<Record<EquipmentKey, boolean>>({
    vp: true,
    tbi: false,
    clim: true,
    pmr: true,
    reseau: true,
  });
  const [diplomas, setDiplomas] = useState<string[]>([]);
  const [customDiploma, setCustomDiploma] = useState("");
  const [status, setStatus] = useState<RoomStatus>("disponible");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    queueMicrotask(() => {
      if (editRoom) {
        setBuildingId(editRoom.building_id);
        setCode(editRoom.code);
        setName(editRoom.name);
        setFloorLevel(editRoom.floor_level);
        setSpaceType(editRoom.space_type);
        setNominalCapacity(editRoom.nominal_capacity);
        setMaxCapacity(editRoom.max_capacity);
        setEquipment({
          vp: Boolean(editRoom.equipment.vp),
          tbi: Boolean(editRoom.equipment.tbi),
          clim: Boolean(editRoom.equipment.clim),
          pmr: Boolean(editRoom.equipment.pmr),
          reseau: Boolean(editRoom.equipment.reseau),
        });
        setDiplomas(editRoom.diploma_programs ?? []);
        setStatus(editRoom.status);
      } else {
        setBuildingId(initialBuildingId || buildings[0]?.id || "");
        setCode("");
        setName("");
        setFloorLevel(0);
        setSpaceType("td");
        setNominalCapacity(30);
        setMaxCapacity(35);
        setEquipment({
          vp: true,
          tbi: false,
          clim: true,
          pmr: true,
          reseau: true,
        });
        setDiplomas([]);
        setStatus("disponible");
      }
      setCustomDiploma("");
      setErrorMsg(null);
    });
  }, [open, editRoom, initialBuildingId, buildings]);

  if (!open) return null;

  function toggleDiploma(label: string) {
    setDiplomas((prev) =>
      prev.includes(label) ? prev.filter((d) => d !== label) : [...prev, label],
    );
  }

  function addCustomDiploma() {
    const cleaned = customDiploma.trim();
    if (!cleaned) return;
    if (!diplomas.includes(cleaned)) {
      setDiplomas((prev) => [...prev, cleaned]);
    }
    setCustomDiploma("");
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (maxCapacity < nominalCapacity) {
      setErrorMsg("La capacité maximale doit être >= capacité nominale.");
      return;
    }
    setSubmitting(true);
    setErrorMsg(null);
    try {
      if (editRoom) {
        await updateRoomApi(editRoom.id, {
          name: name.trim(),
          floor_level: floorLevel,
          space_type: spaceType,
          nominal_capacity: nominalCapacity,
          max_capacity: maxCapacity,
          equipment,
          diploma_programs: diplomas,
          status,
        });
      } else {
        await createRoomApi({
          code: code.trim().toUpperCase(),
          name: name.trim(),
          unit_id: buildingId,
          building_id: buildingId,
          floor_level: floorLevel,
          space_type: spaceType,
          nominal_capacity: nominalCapacity,
          max_capacity: maxCapacity,
          equipment,
          diploma_programs: diplomas,
          status,
        });
      }
      onSaved();
      onClose();
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.message : "Erreur enregistrement salle.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  const allDiplomaChoices = Array.from(
    new Set<string>([...DIPLOMA_PRESETS, ...diplomas]),
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
    >
      <div className="lg-modal max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-3xl p-6">
        <div className="flex items-center justify-between border-b border-[var(--glass-border-subtle)] pb-3">
          <h2 className="text-base font-semibold text-[var(--text-primary)]">
            {editRoom ? t("editRoom") : t("addRoom")}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={t("cancel")}
            className="flex h-9 w-9 items-center justify-center rounded-lg text-[var(--text-muted)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <label className="block text-xs font-medium text-[var(--text-secondary)]">
                Bloc
              </label>
              <select
                value={buildingId}
                disabled={Boolean(editRoom)}
                onChange={(e) => setBuildingId(e.target.value)}
                required
                className="min-h-[42px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-sm text-[var(--text-primary)] disabled:opacity-60"
              >
                {buildings.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name} ({b.code})
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label className="block text-xs font-medium text-[var(--text-secondary)]">
                {t("roomCodeLabel")}
              </label>
              <input
                type="text"
                required
                disabled={Boolean(editRoom)}
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
                placeholder="H-TD-101"
                className="min-h-[42px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 font-mono text-sm text-[var(--text-primary)] disabled:opacity-60"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="space-y-1 sm:col-span-2">
              <label className="block text-xs font-medium text-[var(--text-secondary)]">
                {t("roomNameLabel")}
              </label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Salle TD H-101"
                className="min-h-[42px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-sm text-[var(--text-primary)]"
              />
            </div>

            <div className="space-y-1">
              <label className="block text-xs font-medium text-[var(--text-secondary)]">
                {t("floorLabel")}
              </label>
              <input
                type="number"
                min={-1}
                max={10}
                value={floorLevel}
                onChange={(e) => setFloorLevel(Number(e.target.value) || 0)}
                className="tabular-nums min-h-[42px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-sm text-[var(--text-primary)]"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="space-y-1">
              <label className="block text-xs font-medium text-[var(--text-secondary)]">
                Type
              </label>
              <select
                value={spaceType}
                onChange={(e) => setSpaceType(e.target.value as RoomSpaceType)}
                className="min-h-[42px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs text-[var(--text-primary)]"
              >
                {SPACE_TYPES.map((st) => (
                  <option key={st.value} value={st.value}>
                    {st.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label className="block text-xs font-medium text-[var(--text-secondary)]">
                {t("nominalCapLabel")}
              </label>
              <input
                type="number"
                min={1}
                required
                value={nominalCapacity}
                onChange={(e) =>
                  setNominalCapacity(Math.max(1, Number(e.target.value) || 1))
                }
                className="tabular-nums min-h-[42px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-sm text-[var(--text-primary)]"
              />
            </div>

            <div className="space-y-1">
              <label className="block text-xs font-medium text-[var(--text-secondary)]">
                {t("maxCapLabel")}
              </label>
              <input
                type="number"
                min={1}
                required
                value={maxCapacity}
                onChange={(e) =>
                  setMaxCapacity(Math.max(1, Number(e.target.value) || 1))
                }
                className="tabular-nums min-h-[42px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-sm text-[var(--text-primary)]"
              />
            </div>
          </div>

          <div className="space-y-2">
            <span className="block text-xs font-medium text-[var(--text-secondary)]">
              {t("bookingEquipment")}
            </span>
            <div className="flex flex-wrap gap-2">
              {EQUIPMENT_OPTIONS.map((eq) => {
                const active = equipment[eq.key];
                return (
                  <button
                    key={eq.key}
                    type="button"
                    onClick={() =>
                      setEquipment((prev) => ({ ...prev, [eq.key]: !active }))
                    }
                    className={`lg-chip min-h-[36px] rounded-xl px-3 text-xs font-medium transition ${
                      active
                        ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                        : "text-[var(--text-secondary)]"
                    }`}
                  >
                    {eq.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="space-y-2">
            <span className="block text-xs font-medium text-[var(--text-secondary)]">
              {t("diplomaPrograms")}
            </span>
            <div className="flex flex-wrap gap-1.5">
              {allDiplomaChoices.map((dip) => {
                const active = diplomas.includes(dip);
                return (
                  <button
                    key={dip}
                    type="button"
                    onClick={() => toggleDiploma(dip)}
                    className={`lg-chip min-h-[34px] rounded-xl px-3 text-xs font-medium ${
                      active
                        ? "border-[var(--ubma-blue)] bg-[var(--ubma-blue-soft)] text-[var(--ubma-blue)]"
                        : "text-[var(--text-secondary)]"
                    }`}
                  >
                    {dip}
                  </button>
                );
              })}
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                value={customDiploma}
                onChange={(e) => setCustomDiploma(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addCustomDiploma();
                  }
                }}
                placeholder={t("addDiplomaPlaceholder")}
                className="min-h-[38px] flex-1 rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-3 text-xs text-[var(--text-primary)]"
              />
              <button
                type="button"
                onClick={addCustomDiploma}
                className="lg-chip flex h-[38px] items-center gap-1 rounded-xl px-3 text-xs font-medium text-[var(--text-primary)]"
              >
                <Plus className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              Statut
            </label>
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value as RoomStatus)}
              className="min-h-[42px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs text-[var(--text-primary)]"
            >
              <option value="disponible">{t("statusAvailable")}</option>
              <option value="maintenance">{t("statusMaintenance")}</option>
            </select>
          </div>

          {errorMsg ? (
            <p className="rounded-xl bg-[var(--ubma-crimson-soft)] px-3 py-2 text-xs font-medium text-[var(--ubma-crimson)]">
              {errorMsg}
            </p>
          ) : null}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="lg-chip min-h-[42px] rounded-xl px-4 text-xs font-medium text-[var(--text-secondary)]"
            >
              {t("cancel")}
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="min-h-[42px] rounded-xl bg-[var(--ubma-emerald-strong)] px-5 text-xs font-semibold text-white disabled:opacity-50"
            >
              {submitting ? "…" : t("saveRoom")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
