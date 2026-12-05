"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  Copy,
  Download,
  Layers,
  Plus,
  Send,
  Trash2,
} from "lucide-react";
import {
  bulkUpdateAttributionsApi,
  copyAttributionsApi,
  downloadAttributionsPdfApi,
  getPropertyUnitsApi,
  listAttributionsApi,
  publishAttributionsApi,
  upsertAttributionApi,
  type AttributionItemOut,
  type PropertyUnitOut,
  type SharedSlotItem,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

const DAYS: Array<{ key: SharedSlotItem["day"]; label: string }> = [
  { key: "sun", label: "Dimanche" },
  { key: "mon", label: "Lundi" },
  { key: "tue", label: "Mardi" },
  { key: "wed", label: "Mercredi" },
  { key: "thu", label: "Jeudi" },
];

export default function AttributionPage() {
  const { hasAnyRole } = useAuth();
  const [semester, setSemester] = useState("2026-S1");
  const [items, setItems] = useState<AttributionItemOut[]>([]);
  const [departments, setDepartments] = useState<PropertyUnitOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editingShared, setEditingShared] = useState<AttributionItemOut | null>(
    null,
  );
  const [sharedDraft, setSharedDraft] = useState<SharedSlotItem[]>([]);
  const [blocFilter, setBlocFilter] = useState("all");
  const [selectedRoomIds, setSelectedRoomIds] = useState<string[]>([]);
  const [bulkDeptId, setBulkDeptId] = useState("");

  const canEdit = hasAnyRole(["A3", "N2", "N3", "ADMIN"]);
  const canEditPublished = hasAnyRole(["N2", "N3", "ADMIN"]);
  const canPublish = hasAnyRole(["N2", "N3", "ADMIN"]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [attrRows, deptRows] = await Promise.all([
        listAttributionsApi({ semester }),
        getPropertyUnitsApi("departement"),
      ]);
      setItems(attrRows);
      setDepartments(deptRows);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de chargement");
    } finally {
      setLoading(false);
    }
  }, [semester]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const stats = useMemo(() => {
    const total = items.length;
    const assigned = items.filter(
      (i) => i.department_id || (i.shared_slots && i.shared_slots.length > 0),
    ).length;
    const published = items.filter((i) => i.status === "publiee").length;
    const latestPublished = items
      .map((i) => i.published_at)
      .filter(Boolean)
      .sort()
      .pop();
    return { total, assigned, published, latestPublished };
  }, [items]);

  async function handleCopyPrevious() {
    const prevSemester = semester.endsWith("-S1")
      ? `${Number(semester.slice(0, 4)) - 1}-S2`
      : `${semester.slice(0, 4)}-S1`;
    setBusy(true);
    setBanner(null);
    setError(null);
    try {
      const res = await copyAttributionsApi(prevSemester, semester);
      setBanner(
        `Copie terminée : ${res.copied_count} attributions copiées depuis ${prevSemester} vers ${res.semester} (statut brouillon).`,
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Échec de la copie");
    } finally {
      setBusy(false);
    }
  }

  async function handleAssignDepartment(
    room: AttributionItemOut,
    deptId: string,
  ) {
    setBusy(true);
    setError(null);
    try {
      await upsertAttributionApi(room.room_id, {
        semester,
        department_id: deptId || null,
        shared_slots: deptId ? [] : [],
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Échec d'attribution");
    } finally {
      setBusy(false);
    }
  }

  async function handleBulkAssign() {
    if (selectedRoomIds.length === 0) return;
    setBusy(true);
    setBanner(null);
    setError(null);
    try {
      const res = await bulkUpdateAttributionsApi({
        semester,
        room_ids: selectedRoomIds,
        department_id: bulkDeptId || null,
      });
      setBanner(
        `Lot appliqué : ${res.updated_count} salle(s) mise(s) à jour.${
          res.notified_n1_count > 0
            ? ` ${res.notified_n1_count} chef(s) N1 notifié(s) (AT-04).`
            : ""
        }`,
      );
      setSelectedRoomIds([]);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Échec attribution en lot");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveSharedSlots() {
    if (!editingShared) return;
    setBusy(true);
    setError(null);
    try {
      await upsertAttributionApi(editingShared.room_id, {
        semester,
        department_id: null,
        shared_slots: sharedDraft,
      });
      setEditingShared(null);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Échec sauvegarde créneaux");
    } finally {
      setBusy(false);
    }
  }

  async function handlePublish() {
    setBusy(true);
    setBanner(null);
    setError(null);
    try {
      const res = await publishAttributionsApi(semester);
      setBanner(
        `Attributions ${semester} publiées (${res.published_count} salles). ${res.notified_n1_count} chef(s) de département N1 notifié(s) in-app & email.`,
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Échec de publication");
    } finally {
      setBusy(false);
    }
  }

  const w1Steps = [
    {
      label: "1. Préparer",
      detail: "Copier le semestre précédent",
      done: stats.assigned > 0,
      active: stats.assigned === 0,
    },
    {
      label: "2. Attribuer",
      detail: `${stats.assigned}/${stats.total} salles affectées`,
      done: stats.published > 0,
      active: stats.assigned > 0 && stats.published === 0,
    },
    {
      label: "3. Valider & Publier",
      detail: stats.latestPublished
        ? new Date(stats.latestPublished).toLocaleString("fr-FR")
        : "En attente N2",
      done: stats.published > 0,
      active: false,
    },
    {
      label: "4. Actif dans R2",
      detail: "AP-01 synchronisé",
      done: stats.published > 0,
      active: false,
    },
  ];

  return (
    <div className="space-y-6">
      <div className="lg-panel flex flex-wrap items-center justify-between gap-4 rounded-3xl p-5">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[var(--ubma-blue-soft)] text-[var(--ubma-blue)]">
            <Layers className="h-5 w-5" />
          </div>
          <div>
            <h1 className="font-display text-xl font-bold text-[var(--text-primary)]">
              Attribution Semestrielle des Salles (W1 · M2)
            </h1>
            <p className="text-xs text-[var(--text-secondary)]">
              Répartition par département, partage d&apos;amphis (AT-02) et publication vers R2
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={semester}
            onChange={(e) => setSemester(e.target.value)}
            className="lg-input rounded-xl px-3 py-2 font-mono text-xs font-semibold"
          >
            <option value="2025-S2">2025-S2</option>
            <option value="2026-S1">2026-S1</option>
            <option value="2026-S2">2026-S2</option>
          </select>

          {canEdit ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleCopyPrevious()}
              className="lg-chip inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold text-[var(--text-primary)] disabled:opacity-50"
            >
              <Copy className="h-3.5 w-3.5" />
              <span>Copier le semestre précédent</span>
            </button>
          ) : null}

          {canPublish ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => void handlePublish()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--ubma-emerald)] px-4 py-2 text-xs font-semibold text-white transition hover:opacity-90 disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" />
              <span>Valider et publier</span>
            </button>
          ) : null}

          <button
            type="button"
            onClick={() => void downloadAttributionsPdfApi(semester)}
            className="lg-chip inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold text-[var(--text-primary)]"
          >
            <Download className="h-3.5 w-3.5" />
            <span>D-05 PDF</span>
          </button>
        </div>
      </div>

      <div className="lg-panel grid gap-3 rounded-3xl p-4 sm:grid-cols-4">
        {w1Steps.map((step) => (
          <div
            key={step.label}
            className={`rounded-2xl border p-3 ${
              step.done
                ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)]"
                : step.active
                  ? "border-[var(--ubma-blue)] bg-[var(--ubma-blue-soft)]"
                  : "border-[var(--glass-border-subtle)] bg-[var(--bg-canvas)]"
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-bold text-[var(--text-primary)]">
                {step.label}
              </span>
              {step.done ? (
                <CheckCircle2 className="h-4 w-4 text-[var(--ubma-emerald)]" />
              ) : null}
            </div>
            <p className="mt-1 font-mono text-[11px] text-[var(--text-secondary)]">
              {step.detail}
            </p>
          </div>
        ))}
      </div>

      {banner ? (
        <div className="rounded-2xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] p-3 text-xs font-medium text-[var(--ubma-emerald)]">
          {banner}
        </div>
      ) : null}

      {error ? (
        <div className="rounded-2xl border border-[var(--ubma-crimson)] bg-[var(--ubma-crimson-soft)] p-3 text-xs font-medium text-[var(--ubma-crimson)]">
          {error}
        </div>
      ) : null}

      <div className="lg-panel space-y-4 overflow-x-auto rounded-3xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={blocFilter}
              onChange={(e) => {
                setBlocFilter(e.target.value);
                setSelectedRoomIds([]);
              }}
              className="lg-input rounded-xl px-3 py-1.5 text-xs"
            >
              <option value="all">Tous les blocs ({items.length})</option>
              {Array.from(new Set(items.map((i) => i.building_code)))
                .sort()
                .map((code) => (
                  <option key={code} value={code}>
                    Bloc {code}
                  </option>
                ))}
            </select>

            {canEdit ? (
              <button
                type="button"
                onClick={() => {
                  const filtered = items.filter(
                    (i) =>
                      (blocFilter === "all" || i.building_code === blocFilter) &&
                      i.owner_scope !== "rectorat" &&
                      (canEditPublished || i.status !== "publiee"),
                  );
                  if (selectedRoomIds.length === filtered.length) {
                    setSelectedRoomIds([]);
                  } else {
                    setSelectedRoomIds(filtered.map((f) => f.room_id));
                  }
                }}
                className="lg-chip rounded-xl px-3 py-1.5 text-xs font-semibold"
              >
                {selectedRoomIds.length > 0
                  ? `Désélectionner (${selectedRoomIds.length})`
                  : "Tout sélectionner (filtrés)"}
              </button>
            ) : null}
          </div>

          {canEdit && selectedRoomIds.length > 0 ? (
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={bulkDeptId}
                onChange={(e) => setBulkDeptId(e.target.value)}
                className="lg-input rounded-xl px-3 py-1.5 text-xs"
              >
                <option value="">Faculté (Non attribuée)</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleBulkAssign()}
                className="rounded-xl bg-[var(--ubma-blue-strong)] px-3.5 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
              >
                Appliquer au lot ({selectedRoomIds.length})
              </button>
            </div>
          ) : null}
        </div>

        {loading ? (
          <p className="py-8 text-center text-xs text-[var(--text-muted)]">
            Chargement des attributions…
          </p>
        ) : (
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--glass-border-subtle)] text-[var(--text-muted)]">
                {canEdit ? <th className="py-2 pe-2">Lot</th> : null}
                <th className="py-2 pe-3">Salle</th>
                <th className="py-2 pe-3">Bloc</th>
                <th className="py-2 pe-3">Type / Cap.</th>
                <th className="py-2 pe-3">Département / Partage</th>
                <th className="py-2 pe-3">Statut</th>
                <th className="py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {items
                .filter(
                  (r) => blocFilter === "all" || r.building_code === blocFilter,
                )
                .map((room) => {
                  const rowEditable =
                    canEdit &&
                    room.owner_scope !== "rectorat" &&
                    (canEditPublished || room.status !== "publiee");
                  const checked = selectedRoomIds.includes(room.room_id);
                  return (
                <tr
                  key={room.room_id}
                  className="border-b border-[var(--glass-border-subtle)] last:border-0"
                >
                  {canEdit ? (
                    <td className="py-2.5 pe-2">
                      <input
                        type="checkbox"
                        disabled={!rowEditable}
                        checked={checked}
                        onChange={(e) => {
                          if (e.target.checked) {
                            setSelectedRoomIds((prev) => [
                              ...prev,
                              room.room_id,
                            ]);
                          } else {
                            setSelectedRoomIds((prev) =>
                              prev.filter((id) => id !== room.room_id),
                            );
                          }
                        }}
                        className="h-3.5 w-3.5 accent-[var(--ubma-blue)]"
                      />
                    </td>
                  ) : null}
                  <td className="py-2.5 pe-3 font-mono font-bold text-[var(--text-primary)]">
                    {room.room_code}
                  </td>
                  <td className="py-2.5 pe-3 font-mono text-[var(--text-secondary)]">
                    {room.building_code}
                  </td>
                  <td className="py-2.5 pe-3 font-mono">
                    {room.space_type} · {room.nominal_capacity} (Ex:{" "}
                    {room.exam_capacity})
                  </td>
                  <td className="py-2.5 pe-3">
                    {room.shared_slots.length > 0 ? (
                      <span className="rounded-lg bg-[var(--ubma-blue-soft)] px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--ubma-blue)]">
                        Partagé ({room.shared_slots.length} créneaux)
                      </span>
                    ) : rowEditable ? (
                      <select
                        value={room.department_id ?? ""}
                        disabled={busy}
                        onChange={(e) =>
                          void handleAssignDepartment(room, e.target.value)
                        }
                        className="lg-input rounded-lg px-2 py-1 text-xs"
                      >
                        <option value="">Faculté (Non attribuée)</option>
                        {departments.map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.name}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <span>
                        {room.department_name ??
                          (room.owner_scope === "rectorat"
                            ? "Rectorat (RG-01)"
                            : "Pool Faculté")}
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 pe-3">
                    <span
                      className={`rounded-lg px-2 py-0.5 font-mono text-[11px] font-semibold ${
                        room.status === "publiee"
                          ? "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                          : room.status === "brouillon"
                            ? "bg-[var(--ubma-amber-soft)] text-[var(--ubma-amber)]"
                            : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {room.status}
                    </span>
                  </td>
                  <td className="py-2.5">
                    {rowEditable ? (
                      <button
                        type="button"
                        onClick={() => {
                          setEditingShared(room);
                          setSharedDraft([...(room.shared_slots ?? [])]);
                        }}
                        className="lg-chip rounded-lg px-2.5 py-1 text-[11px] font-semibold text-[var(--text-primary)]"
                      >
                        Créneaux partagés
                      </button>
                    ) : null}
                  </td>
                </tr>
                  );
                })}
            </tbody>
          </table>
        )}
      </div>

      {editingShared ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="lg-modal w-full max-w-xl space-y-4 rounded-3xl p-6">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-[var(--text-primary)]">
                Partage hebdomadaire (AT-02) — {editingShared.room_code}
              </h2>
              <button
                type="button"
                onClick={() => setEditingShared(null)}
                className="text-xs font-semibold text-[var(--text-muted)]"
              >
                Fermer
              </button>
            </div>

            <div className="max-h-72 space-y-2 overflow-y-auto">
              {sharedDraft.map((slot, idx) => (
                <div
                  key={`${slot.day}-${idx}`}
                  className="grid grid-cols-12 items-center gap-2 rounded-xl border border-[var(--glass-border-subtle)] p-2"
                >
                  <select
                    value={slot.day}
                    onChange={(e) => {
                      const next = [...sharedDraft];
                      next[idx] = {
                        ...slot,
                        day: e.target.value as SharedSlotItem["day"],
                      };
                      setSharedDraft(next);
                    }}
                    className="lg-input col-span-3 rounded-lg px-2 py-1 text-xs"
                  >
                    {DAYS.map((d) => (
                      <option key={d.key} value={d.key}>
                        {d.label}
                      </option>
                    ))}
                  </select>
                  <input
                    type="time"
                    value={slot.start}
                    onChange={(e) => {
                      const next = [...sharedDraft];
                      next[idx] = { ...slot, start: e.target.value };
                      setSharedDraft(next);
                    }}
                    className="lg-input col-span-2 rounded-lg px-2 py-1 font-mono text-xs"
                  />
                  <input
                    type="time"
                    value={slot.end}
                    onChange={(e) => {
                      const next = [...sharedDraft];
                      next[idx] = { ...slot, end: e.target.value };
                      setSharedDraft(next);
                    }}
                    className="lg-input col-span-2 rounded-lg px-2 py-1 font-mono text-xs"
                  />
                  <select
                    value={slot.department_id}
                    onChange={(e) => {
                      const next = [...sharedDraft];
                      next[idx] = { ...slot, department_id: e.target.value };
                      setSharedDraft(next);
                    }}
                    className="lg-input col-span-4 rounded-lg px-2 py-1 text-xs"
                  >
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() =>
                      setSharedDraft(sharedDraft.filter((_, i) => i !== idx))
                    }
                    className="col-span-1 flex justify-center text-[var(--ubma-crimson)]"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>

            <div className="flex items-center justify-between pt-2">
              <button
                type="button"
                onClick={() => {
                  const defaultDept = departments[0]?.id ?? "";
                  setSharedDraft([
                    ...sharedDraft,
                    {
                      day: "sun",
                      start: "08:00",
                      end: "12:00",
                      department_id: defaultDept,
                    },
                  ]);
                }}
                className="lg-chip inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Ajouter un créneau</span>
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleSaveSharedSlots()}
                className="rounded-xl bg-[var(--ubma-emerald)] px-4 py-2 text-xs font-semibold text-white"
              >
                Enregistrer le partage
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
