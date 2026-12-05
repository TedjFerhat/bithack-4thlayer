"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ArrowRightLeft,
  Boxes,
  Download,
  History,
  Pencil,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import {
  createInventoryItemApi,
  deleteInventoryItemApi,
  downloadInventoryCsvApi,
  downloadInventoryPdfApi,
  listInventoryApi,
  listInventoryMovementsApi,
  moveInventoryItemApi,
  searchRoomsApi,
  updateInventoryItemApi,
  type InventoryCondition,
  type InventoryItemOut,
  type InventoryMovementOut,
  type RoomOut,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function InventoryPage() {
  const { hasAnyRole } = useAuth();
  const [items, setItems] = useState<InventoryItemOut[]>([]);
  const [rooms, setRooms] = useState<RoomOut[]>([]);
  const [q, setQ] = useState("");
  const [condition, setCondition] = useState<InventoryCondition | "">("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const [moveTarget, setMoveTarget] = useState<InventoryItemOut | null>(null);
  const [toRoomId, setToRoomId] = useState("");
  const [reason, setReason] = useState("");
  const [moving, setMoving] = useState(false);

  const [createOpen, setCreateOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<InventoryItemOut | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<InventoryItemOut | null>(
    null,
  );
  const [deleteReason, setDeleteReason] = useState("");
  const [formNumber, setFormNumber] = useState("");
  const [formDesignation, setFormDesignation] = useState("");
  const [formCategory, setFormCategory] = useState("mobilier");
  const [formCondition, setFormCondition] =
    useState<InventoryCondition>("bon");
  const [formRoomId, setFormRoomId] = useState("");
  const [formEntryDate, setFormEntryDate] = useState("");
  const [saving, setSaving] = useState(false);

  const [historyItem, setHistoryItem] = useState<InventoryItemOut | null>(null);
  const [movements, setMovements] = useState<InventoryMovementOut[]>([]);

  const canWrite = hasAnyRole(["A3", "N2", "N3", "ADMIN"]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [invRows, roomsRes] = await Promise.all([
        listInventoryApi({
          q: q.trim() || undefined,
          condition: condition || undefined,
          limit: 300,
        }),
        searchRoomsApi({}),
      ]);
      setItems(invRows);
      setRooms(roomsRes.data.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de chargement");
    } finally {
      setLoading(false);
    }
  }, [q, condition]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function openHistory(item: InventoryItemOut) {
    setHistoryItem(item);
    try {
      const rows = await listInventoryMovementsApi(item.id);
      setMovements(rows);
    } catch {
      setMovements([]);
    }
  }

  async function handleConfirmMove() {
    if (!moveTarget || !toRoomId || !reason.trim()) return;
    setMoving(true);
    setError(null);
    setBanner(null);
    try {
      const res = await moveInventoryItemApi(moveTarget.id, {
        to_room_id: toRoomId,
        reason: reason.trim(),
      });
      setBanner(
        `${res.item.inventory_number} déplacé vers ${res.item.room_code} (mouvement tracé RG-15).`,
      );
      setMoveTarget(null);
      setReason("");
      await loadData();
      await openHistory(res.item);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Échec du transfert");
    } finally {
      setMoving(false);
    }
  }

  function openCreateModal() {
    setFormNumber("");
    setFormDesignation("");
    setFormCategory("mobilier");
    setFormCondition("bon");
    setFormRoomId(rooms[0]?.id ?? "");
    setFormEntryDate(new Date().toISOString().slice(0, 10));
    setCreateOpen(true);
  }

  function openEditModal(item: InventoryItemOut) {
    setFormNumber(item.inventory_number);
    setFormDesignation(item.designation);
    setFormCategory(item.category);
    setFormCondition(item.condition);
    setFormRoomId(item.room_id);
    setFormEntryDate(item.entry_date);
    setEditTarget(item);
  }

  async function handleSaveCreate() {
    if (!formNumber.trim() || !formDesignation.trim() || !formRoomId) return;
    setSaving(true);
    setError(null);
    setBanner(null);
    try {
      const created = await createInventoryItemApi({
        inventory_number: formNumber.trim(),
        designation: formDesignation.trim(),
        category: formCategory.trim() || "mobilier",
        condition: formCondition,
        room_id: formRoomId,
        entry_date: formEntryDate,
      });
      setBanner(
        `Bien ${created.inventory_number} ajouté en ${created.room_code} (journalisé RG-16).`,
      );
      setCreateOpen(false);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Échec de création");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveEdit() {
    if (!editTarget || !formNumber.trim() || !formDesignation.trim()) return;
    setSaving(true);
    setError(null);
    setBanner(null);
    try {
      const updated = await updateInventoryItemApi(editTarget.id, {
        inventory_number: formNumber.trim(),
        designation: formDesignation.trim(),
        category: formCategory.trim() || "mobilier",
        condition: formCondition,
        room_id: formRoomId,
        entry_date: formEntryDate,
      });
      setBanner(
        `Bien ${updated.inventory_number} mis à jour (journalisé RG-16).`,
      );
      setEditTarget(null);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Échec de modification");
    } finally {
      setSaving(false);
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return;
    setSaving(true);
    setError(null);
    setBanner(null);
    try {
      const res = await deleteInventoryItemApi(
        deleteTarget.id,
        deleteReason.trim() || undefined,
      );
      setBanner(
        `Bien ${res.inventory_number} réformé / supprimé (journalisé RG-16).`,
      );
      if (historyItem?.id === deleteTarget.id) {
        setHistoryItem(null);
      }
      setDeleteTarget(null);
      setDeleteReason("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Échec de suppression");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="lg-panel flex flex-wrap items-center justify-between gap-4 rounded-3xl p-5">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]">
            <Boxes className="h-5 w-5" />
          </div>
          <div>
            <h1 className="font-display text-xl font-bold text-[var(--text-primary)]">
              Inventaire Physique R7 (SA-03 · RG-15)
            </h1>
            <p className="text-xs text-[var(--text-secondary)]">
              {items.length} équipements tracés ·{" "}
              {canWrite ? "CRUD complet R7" : "Lecture seule (N1/A2/N4)"}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {canWrite ? (
            <button
              type="button"
              onClick={openCreateModal}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--ubma-emerald-strong)] px-3.5 py-2 text-xs font-semibold text-white"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>Ajouter un bien</span>
            </button>
          ) : null}
          <button
            type="button"
            onClick={() => void downloadInventoryPdfApi()}
            className="lg-chip inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold"
          >
            <Download className="h-3.5 w-3.5" />
            <span>D-03 PDF</span>
          </button>
          <button
            type="button"
            onClick={() => void downloadInventoryCsvApi()}
            className="lg-chip inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold"
          >
            <Download className="h-3.5 w-3.5" />
            <span>D-03 CSV</span>
          </button>
        </div>
      </div>

      <div className="lg-panel flex flex-wrap items-center gap-3 rounded-2xl p-4">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Rechercher INV-R7-xxxx, désignation, catégorie…"
            className="lg-input w-full rounded-xl py-2 pe-3 ps-9 text-xs"
          />
        </div>
        <select
          value={condition}
          onChange={(e) => setCondition(e.target.value as InventoryCondition | "")}
          className="lg-input rounded-xl px-3 py-2 text-xs"
        >
          <option value="">Tous états</option>
          <option value="neuf">Neuf</option>
          <option value="bon">Bon</option>
          <option value="usure">Usure</option>
          <option value="hors_service">Hors service</option>
        </select>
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

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg-panel overflow-x-auto rounded-3xl p-5 lg:col-span-2">
          {loading ? (
            <p className="py-8 text-center text-xs text-[var(--text-muted)]">
              Chargement de l&apos;inventaire R7…
            </p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--glass-border-subtle)] text-[var(--text-muted)]">
                  <th className="py-2 pe-3">N° R7</th>
                  <th className="py-2 pe-3">Désignation</th>
                  <th className="py-2 pe-3">État</th>
                  <th className="py-2 pe-3">Salle</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.slice(0, 100).map((item) => (
                  <tr
                    key={item.id}
                    className="border-b border-[var(--glass-border-subtle)] last:border-0"
                  >
                    <td className="py-2 pe-3 font-mono font-bold text-[var(--ubma-blue)]">
                      {item.inventory_number}
                    </td>
                    <td className="py-2 pe-3">
                      <p className="font-medium text-[var(--text-primary)]">
                        {item.designation}
                      </p>
                      <p className="text-[11px] text-[var(--text-muted)]">
                        {item.category} · {item.entry_date}
                      </p>
                    </td>
                    <td className="py-2 pe-3">
                      <span
                        className={`rounded-md px-2 py-0.5 font-mono text-[10px] font-semibold ${
                          item.condition === "hors_service"
                            ? "bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]"
                            : item.condition === "usure"
                              ? "bg-[var(--ubma-amber-soft)] text-[var(--ubma-amber)]"
                              : "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                        }`}
                      >
                        {item.condition}
                      </span>
                    </td>
                    <td className="py-2 pe-3 font-mono font-semibold">
                      {item.room_code}
                    </td>
                    <td className="py-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => void openHistory(item)}
                          className="lg-chip inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-semibold"
                        >
                          <History className="h-3 w-3" />
                          <span>Suivi</span>
                        </button>
                        {canWrite ? (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                setMoveTarget(item);
                                const firstOther = rooms.find(
                                  (r) => r.id !== item.room_id,
                                );
                                setToRoomId(firstOther?.id ?? "");
                                setReason("");
                              }}
                              className="inline-flex items-center gap-1 rounded-lg bg-[var(--ubma-blue-soft)] px-2 py-1 text-[11px] font-semibold text-[var(--ubma-blue)]"
                            >
                              <ArrowRightLeft className="h-3 w-3" />
                              <span>Déplacer</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => openEditModal(item)}
                              className="lg-chip inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-semibold"
                            >
                              <Pencil className="h-3 w-3" />
                              <span>Modifier</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setDeleteTarget(item);
                                setDeleteReason("");
                              }}
                              className="inline-flex items-center gap-1 rounded-lg bg-[var(--ubma-crimson-soft)] px-2 py-1 text-[11px] font-semibold text-[var(--ubma-crimson)]"
                            >
                              <Trash2 className="h-3 w-3" />
                            </button>
                          </>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="lg-panel rounded-3xl p-5">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
            <History className="h-4 w-4 text-[var(--ubma-emerald)]" />
            <span>Historique des déplacements (RG-15)</span>
          </h2>
          {historyItem ? (
            <div className="space-y-3">
              <div className="rounded-2xl bg-[var(--bg-canvas)] p-3">
                <p className="font-mono text-xs font-bold text-[var(--ubma-blue)]">
                  {historyItem.inventory_number}
                </p>
                <p className="text-xs font-medium text-[var(--text-primary)]">
                  {historyItem.designation}
                </p>
                <p className="text-[11px] text-[var(--text-muted)]">
                  Salle actuelle : {historyItem.room_code}
                </p>
              </div>
              <div className="space-y-2">
                {movements.map((m) => (
                  <div
                    key={m.id}
                    className="rounded-xl border border-[var(--glass-border-subtle)] p-3 text-xs"
                  >
                    <p className="font-mono font-semibold text-[var(--text-primary)]">
                      {m.from_room_code ?? "Entrée R7"} → {m.to_room_code}
                    </p>
                    <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                      {m.reason}
                    </p>
                    <p className="mt-1 font-mono text-[10px] text-[var(--text-muted)]">
                      {new Date(m.moved_at).toLocaleString("fr-FR")}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="text-xs text-[var(--text-muted)]">
              Sélectionnez « Suivi » sur un équipement pour afficher sa traçabilité.
            </p>
          )}
        </div>
      </div>

      {moveTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="lg-modal w-full max-w-md space-y-4 rounded-3xl p-6">
            <h2 className="text-base font-bold text-[var(--text-primary)]">
              Déplacer un bien — {moveTarget.inventory_number}
            </h2>
            <p className="text-xs text-[var(--text-secondary)]">
              {moveTarget.designation} (actuellement en{" "}
              <span className="font-mono font-bold">{moveTarget.room_code}</span>)
            </p>
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold">
                  Salle de destination
                </label>
                <select
                  value={toRoomId}
                  onChange={(e) => setToRoomId(e.target.value)}
                  className="lg-input w-full rounded-xl px-3 py-2 text-xs"
                >
                  {rooms
                    .filter((r) => r.id !== moveTarget.room_id)
                    .map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.code} — {r.name}
                      </option>
                    ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold">
                  Motif du transfert (RG-15 / RG-16)
                </label>
                <input
                  type="text"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Ex: Réaffectation TP semestre S1"
                  className="lg-input w-full rounded-xl px-3 py-2 text-xs"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setMoveTarget(null)}
                className="lg-chip rounded-xl px-4 py-2 text-xs font-semibold"
              >
                Annuler
              </button>
              <button
                type="button"
                disabled={moving || !toRoomId || !reason.trim()}
                onClick={() => void handleConfirmMove()}
                className="rounded-xl bg-[var(--ubma-emerald)] px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
              >
                Confirmer le déplacement
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {createOpen || editTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="lg-modal w-full max-w-md space-y-4 rounded-3xl p-6">
            <h2 className="text-base font-bold text-[var(--text-primary)]">
              {editTarget
                ? `Modifier — ${editTarget.inventory_number}`
                : "Ajouter un bien R7"}
            </h2>
            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block font-semibold">N° Inventaire R7</label>
                <input
                  type="text"
                  value={formNumber}
                  onChange={(e) => setFormNumber(e.target.value)}
                  placeholder="INV-R7-0301"
                  className="lg-input w-full rounded-xl px-3 py-2 font-mono"
                />
              </div>
              <div>
                <label className="mb-1 block font-semibold">Désignation</label>
                <input
                  type="text"
                  value={formDesignation}
                  onChange={(e) => setFormDesignation(e.target.value)}
                  placeholder="Vidéoprojecteur Epson 4K"
                  className="lg-input w-full rounded-xl px-3 py-2"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block font-semibold">Catégorie</label>
                  <input
                    type="text"
                    value={formCategory}
                    onChange={(e) => setFormCategory(e.target.value)}
                    className="lg-input w-full rounded-xl px-3 py-2"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-semibold">État</label>
                  <select
                    value={formCondition}
                    onChange={(e) =>
                      setFormCondition(e.target.value as InventoryCondition)
                    }
                    className="lg-input w-full rounded-xl px-3 py-2"
                  >
                    <option value="neuf">Neuf</option>
                    <option value="bon">Bon</option>
                    <option value="usure">Usure</option>
                    <option value="hors_service">Hors service</option>
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block font-semibold">Salle</label>
                  <select
                    value={formRoomId}
                    onChange={(e) => setFormRoomId(e.target.value)}
                    className="lg-input w-full rounded-xl px-3 py-2"
                  >
                    {rooms.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.code} — {r.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block font-semibold">Date entrée</label>
                  <input
                    type="date"
                    value={formEntryDate}
                    onChange={(e) => setFormEntryDate(e.target.value)}
                    className="lg-input w-full rounded-xl px-3 py-2 font-mono"
                  />
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  setCreateOpen(false);
                  setEditTarget(null);
                }}
                className="lg-chip rounded-xl px-4 py-2 text-xs font-semibold"
              >
                Annuler
              </button>
              <button
                type="button"
                disabled={saving || !formNumber.trim() || !formDesignation.trim()}
                onClick={() =>
                  void (editTarget ? handleSaveEdit() : handleSaveCreate())
                }
                className="rounded-xl bg-[var(--ubma-emerald-strong)] px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
              >
                {saving ? "…" : editTarget ? "Enregistrer" : "Créer"}
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {deleteTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="lg-modal w-full max-w-md space-y-4 rounded-3xl p-6">
            <h2 className="text-base font-bold text-[var(--ubma-crimson)]">
              Supprimer / Réformer — {deleteTarget.inventory_number}
            </h2>
            <p className="text-xs text-[var(--text-secondary)]">
              {deleteTarget.designation} ({deleteTarget.room_code})
            </p>
            <div>
              <label className="mb-1 block text-xs font-semibold">
                Motif de réforme (RG-16, optionnel)
              </label>
              <input
                type="text"
                value={deleteReason}
                onChange={(e) => setDeleteReason(e.target.value)}
                placeholder="Ex: Matériel obsolète ou irréparable"
                className="lg-input w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="lg-chip rounded-xl px-4 py-2 text-xs font-semibold"
              >
                Annuler
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => void handleConfirmDelete()}
                className="rounded-xl bg-[var(--ubma-crimson-strong)] px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
              >
                {saving ? "…" : "Confirmer la suppression"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
