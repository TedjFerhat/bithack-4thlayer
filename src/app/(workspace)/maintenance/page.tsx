"use client";

import {
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type FormEvent,
} from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Clock,
  Coins,
  Flame,
  Plus,
  Search,
  ShieldAlert,
  Sparkles,
  Wrench,
  X,
} from "lucide-react";
import { useWorkspace } from "@/components/shell/workspace-context";
import {
  advanceMaintenanceClockApi,
  ApiError,
  budgetCheckMaintenanceTicketApi,
  createMaintenanceTicketApi,
  getMaintenanceTicketApi,
  listInventoryApi,
  listMaintenanceTicketsApi,
  planMaintenanceTicketApi,
  progressMaintenanceTicketApi,
  type AdvanceClockResponse,
  type InventoryItemOut,
  type MaintenanceProviderType,
  type MaintenanceTicketOut,
  type MaintenanceUrgency,
  type VisionTriageResponse,
  visionTriageApi,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  formatAlgiersDateTime,
  formatMaintenanceStatus,
  formatUrgency,
} from "@/lib/formatters";
import { useI18n } from "@/lib/i18n";

const W2_STEPS = [
  "declare",
  "planifie",
  "en_cours",
  "resolu",
  "cloture",
] as const;

function MaintenanceInner() {
  const { user } = useAuth();
  const { t, locale } = useI18n();
  const { cachedRooms, refreshWorkspaceRooms } = useWorkspace();
  const searchParams = useSearchParams();
  const prefillRoomId = searchParams.get("room") ?? "";

  const canManage =
    user?.role === "ADMIN" ||
    user?.role === "N2" ||
    user?.role === "N3" ||
    (user?.role === "A3" && user?.sub_role === "responsable_maintenance");
  const canUpdateProgress =
    canManage ||
    (user?.role === "A3" && user?.sub_role === "agent_maintenance");

  const [tickets, setTickets] = useState<MaintenanceTicketOut[]>([]);
  const [archivedTickets, setArchivedTickets] = useState<
    MaintenanceTicketOut[]
  >([]);
  const [viewTab, setViewTab] = useState<"active" | "archive">("active");
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [urgencyFilter, setUrgencyFilter] = useState("");
  const [selectedTicket, setSelectedTicket] =
    useState<MaintenanceTicketOut | null>(null);
  const [declareOpen, setDeclareOpen] = useState(Boolean(prefillRoomId));

  const [roomId, setRoomId] = useState(prefillRoomId);
  const [inventoryItems, setInventoryItems] = useState<InventoryItemOut[]>([]);
  const [inventoryItemId, setInventoryItemId] = useState("");
  const [isBlocking, setIsBlocking] = useState(false);
  const [description, setDescription] = useState("");
  const [urgency, setUrgency] = useState<MaintenanceUrgency>("moyenne");
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [triage, setTriage] = useState<VisionTriageResponse | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [receiptMsg, setReceiptMsg] = useState<string | null>(null);
  const [clockBusy, setClockBusy] = useState(false);
  const [clockResult, setClockResult] = useState<AdvanceClockResponse | null>(null);

  const [planProvider, setPlanProvider] =
    useState<MaintenanceProviderType>("interne");
  const [planProviderName, setPlanProviderName] = useState("");
  const [planQuote, setPlanQuote] = useState("");
  const [progressStatus, setProgressStatus] = useState<
    "en_cours" | "resolu" | "cloture"
  >("en_cours");
  const [progressPct, setProgressPct] = useState(50);
  const [finalCost, setFinalCost] = useState("");
  const [actionBusy, setActionBusy] = useState(false);

  const roomCodeMap = useMemo(() => {
    const map = new Map<string, string>();
    for (const r of cachedRooms) {
      map.set(r.id, `${r.code} · ${r.name}`);
    }
    return map;
  }, [cachedRooms]);

  const filteredTickets = useMemo(() => {
    const base = viewTab === "archive" ? archivedTickets : tickets;
    const q = searchQuery.trim().toLowerCase();
    return base.filter((tk) => {
      if (statusFilter && tk.status !== statusFilter) return false;
      if (urgencyFilter && tk.urgency !== urgencyFilter) return false;
      if (!q) return true;
      const roomLabel = (roomCodeMap.get(tk.room_id) ?? "").toLowerCase();
      return (
        tk.ticket_number.toLowerCase().includes(q) ||
        roomLabel.includes(q) ||
        String(tk.ai_triage_result?.fault_category ?? "")
          .toLowerCase()
          .includes(q) ||
        (tk.provider_name ?? "").toLowerCase().includes(q) ||
        tk.description.toLowerCase().includes(q) ||
        tk.status.toLowerCase().includes(q) ||
        formatMaintenanceStatus(tk.status, locale).toLowerCase().includes(q)
      );
    });
  }, [
    viewTab,
    tickets,
    archivedTickets,
    searchQuery,
    statusFilter,
    urgencyFilter,
    roomCodeMap,
    locale,
  ]);

  const loadTickets = useCallback(async () => {
    try {
      const [activeList, archiveList] = await Promise.all([
        listMaintenanceTicketsApi("active"),
        listMaintenanceTicketsApi("archive"),
      ]);
      setTickets(activeList);
      setArchivedTickets(archiveList);
    } catch {
      return;
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void loadTickets();
    });
  }, [loadTickets]);

  useEffect(() => {
    if (!roomId && cachedRooms.length > 0) {
      queueMicrotask(() => {
        setRoomId(prefillRoomId || cachedRooms[0].id);
      });
    }
  }, [roomId, cachedRooms, prefillRoomId]);

  useEffect(() => {
    if (!roomId) {
      setInventoryItems([]);
      setInventoryItemId("");
      return;
    }
    let active = true;
    listInventoryApi({ room_id: roomId, limit: 100 })
      .then((items) => {
        if (!active) return;
        setInventoryItems(items);
        setInventoryItemId("");
      })
      .catch(() => {
        if (!active) return;
        setInventoryItems([]);
      });
    return () => {
      active = false;
    };
  }, [roomId]);

  async function handleAdvanceClock(hours: number) {
    setClockBusy(true);
    setErrorMsg(null);
    try {
      const res = await advanceMaintenanceClockApi(hours);
      setClockResult(res);
      await loadTickets();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Erreur horloge SLA.");
    } finally {
      setClockBusy(false);
    }
  }

  async function handleAnalyzeAi() {
    if (!roomId) return;
    setAnalyzing(true);
    setErrorMsg(null);
    try {
      const form = new FormData();
      form.append("room_id", roomId);
      if (description.trim()) form.append("note", description.trim());
      if (photoFile) form.append("photo", photoFile);
      const res = await visionTriageApi(form);
      setTriage(res);
      setDescription(res.description_fr);
      setUrgency(res.urgency);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Erreur analyse IA.");
    } finally {
      setAnalyzing(false);
    }
  }

  async function handleSubmitTicket(e: FormEvent) {
    e.preventDefault();
    if (!roomId) return;
    setSubmitting(true);
    setErrorMsg(null);
    try {
      const form = new FormData();
      form.append("room_id", roomId);
      form.append("description", description.trim());
      form.append("urgency", urgency);
      form.append("is_blocking", isBlocking ? "true" : "false");
      if (inventoryItemId) form.append("inventory_item_id", inventoryItemId);
      if (photoFile) form.append("photo", photoFile);
      if (triage) {
        form.append("ai_triage_result", JSON.stringify(triage));
        if (triage.exam_escalation_flag) {
          form.append("exam_escalation_flag", "true");
        }
      }
      const created = await createMaintenanceTicketApi(form);
      setReceiptMsg(created.receipt_reference);
      setDeclareOpen(false);
      setDescription("");
      setInventoryItemId("");
      setIsBlocking(false);
      setPhotoFile(null);
      setTriage(null);
      await Promise.all([loadTickets(), refreshWorkspaceRooms()]);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Erreur déclaration.");
    } finally {
      setSubmitting(false);
    }
  }

  async function openDetail(id: string) {
    try {
      const detail = await getMaintenanceTicketApi(id);
      setSelectedTicket(detail);
      setProgressPct(detail.progress_pct);
      setPlanQuote(detail.quote_amount ?? "");
      setFinalCost(detail.final_cost ?? "");
    } catch {
      return;
    }
  }

  async function handlePlan() {
    if (!selectedTicket) return;
    setActionBusy(true);
    try {
      const now = new Date();
      const end = new Date(now.getTime() + 6 * 3600_000);
      await planMaintenanceTicketApi(selectedTicket.id, {
        scheduled_start: now.toISOString(),
        scheduled_end: end.toISOString(),
        provider_type: planProvider,
        provider_name: planProviderName.trim() || undefined,
        quote_amount: planQuote.trim() || undefined,
      });
      await Promise.all([
        openDetail(selectedTicket.id),
        loadTickets(),
        refreshWorkspaceRooms(),
      ]);
    } finally {
      setActionBusy(false);
    }
  }

  async function handleBudgetCheck() {
    if (!selectedTicket) return;
    setActionBusy(true);
    try {
      await budgetCheckMaintenanceTicketApi(
        selectedTicket.id,
        planQuote.trim() || undefined,
      );
      await Promise.all([openDetail(selectedTicket.id), loadTickets()]);
    } finally {
      setActionBusy(false);
    }
  }

  async function handleProgressUpdate() {
    if (!selectedTicket) return;
    setActionBusy(true);
    try {
      await progressMaintenanceTicketApi(selectedTicket.id, {
        status: progressStatus,
        progress_pct: progressStatus === "en_cours" ? progressPct : 100,
        final_cost: finalCost.trim() || undefined,
      });
      if (progressStatus === "cloture") {
        setTickets((prev) => prev.filter((t) => t.id !== selectedTicket.id));
        setSelectedTicket(null);
        setReceiptMsg(
          "Ticket clôturé, salle libérée et archivé dans le journal",
        );
        await Promise.all([loadTickets(), refreshWorkspaceRooms()]);
      } else {
        await Promise.all([
          openDetail(selectedTicket.id),
          loadTickets(),
          refreshWorkspaceRooms(),
        ]);
      }
    } finally {
      setActionBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl font-bold tracking-tight text-[var(--text-primary)]">
            {t("navMaintenance")}
          </h1>
          <p className="text-xs text-[var(--text-secondary)]">
            W2 · Vision Triage IA · R7 MGx
          </p>
        </div>

        <button
          type="button"
          onClick={() => setDeclareOpen(true)}
          className="inline-flex min-h-[42px] items-center gap-1.5 rounded-xl bg-[var(--ubma-crimson-strong)] px-4 text-xs font-semibold text-white transition hover:opacity-95"
        >
          <Plus className="h-4 w-4" />
          <span>{t("maintDeclareBtn").replace(/^\+\s*/, "")}</span>
        </button>
      </div>

      {canManage ? (
        <section className="lg-panel flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
          <div className="flex flex-wrap items-center gap-2">
            <Clock className="h-4 w-4 text-[var(--ubma-gold)]" />
            <span className="text-xs font-semibold text-[var(--text-primary)]">
              Avancer l&apos;horloge SLA (MA-06)
            </span>
            {[24, 72, 168].map((h) => (
              <button
                key={h}
                type="button"
                disabled={clockBusy}
                onClick={() => handleAdvanceClock(h)}
                className="min-h-[34px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs font-semibold text-[var(--text-primary)] hover:border-[var(--ubma-gold)] disabled:opacity-50"
              >
                +{h}h
              </button>
            ))}
            <button
              type="button"
              disabled={clockBusy}
              onClick={() => handleAdvanceClock(0)}
              className="min-h-[34px] rounded-xl border border-[var(--glass-border-subtle)] px-3 text-xs font-medium text-[var(--text-secondary)] disabled:opacity-50"
            >
              Reset 0h
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs">
            {clockResult ? (
              <span className="tabular-nums font-mono text-[var(--ubma-gold)]">
                +{clockResult.total_offset_hours}h · L1: {clockResult.escalated_level_1.length} · L2:{" "}
                {clockResult.escalated_level_2.length}
              </span>
            ) : null}
          </div>
        </section>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => {
            setViewTab("active");
            setStatusFilter("");
          }}
          className={`lg-chip min-h-[38px] rounded-xl px-4 text-xs font-semibold ${
            viewTab === "active"
              ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
              : "text-[var(--text-secondary)]"
          }`}
        >
          Liste des pannes ({tickets.length})
        </button>
        <button
          type="button"
          onClick={() => {
            setViewTab("archive");
            setStatusFilter("");
          }}
          className={`lg-chip min-h-[38px] rounded-xl px-4 text-xs font-semibold ${
            viewTab === "archive"
              ? "border-[var(--ubma-blue)] bg-[var(--ubma-blue-soft)] text-[var(--ubma-blue)]"
              : "text-[var(--text-secondary)]"
          }`}
        >
          Journal des clôtures (Historique) ({archivedTickets.length})
        </button>
      </div>

      <section className="lg-panel flex flex-wrap items-center gap-3 rounded-2xl p-3.5">
        <div className="relative min-w-[240px] flex-1">
          <Search className="pointer-events-none absolute top-1/2 start-3 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Rechercher par n° ticket, salle (H01, J01, Amphi 01), catégorie, description ou statut..."
            className="min-h-[40px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-white ps-9 pe-3 text-xs text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-white px-3 text-xs text-[var(--text-primary)]"
        >
          <option value="">Tous les statuts</option>
          <option value="declare">Déclaré</option>
          <option value="planifie">Planifié</option>
          <option value="en_cours">En cours</option>
          <option value="resolu">Résolu</option>
          <option value="cloture">Clôturé</option>
        </select>
        <select
          value={urgencyFilter}
          onChange={(e) => setUrgencyFilter(e.target.value)}
          className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] bg-white px-3 text-xs text-[var(--text-primary)]"
        >
          <option value="">Toutes urgences</option>
          <option value="critique">Critique</option>
          <option value="urgent">Urgent</option>
          <option value="haute">Haute</option>
          <option value="moyenne">Moyenne</option>
          <option value="basse">Basse</option>
        </select>
        {searchQuery || statusFilter || urgencyFilter ? (
          <button
            type="button"
            onClick={() => {
              setSearchQuery("");
              setStatusFilter("");
              setUrgencyFilter("");
            }}
            className="min-h-[40px] rounded-xl border border-[var(--glass-border-subtle)] px-3 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            Réinitialiser
          </button>
        ) : null}
      </section>

      {receiptMsg ? (
        <div className="flex items-center justify-between rounded-2xl border border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] px-4 py-3 text-xs font-semibold text-[var(--ubma-emerald)]">
          <span className="inline-flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4" />
            {receiptMsg}
          </span>
          <button type="button" onClick={() => setReceiptMsg(null)}>
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : null}

      {filteredTickets.length === 0 ? (
        <div className="lg-panel rounded-2xl p-10 text-center text-sm text-[var(--text-muted)]">
          {t("maintNoTickets")}
        </div>
      ) : (
        <div className="lg-panel divide-y divide-[var(--glass-border-subtle)] overflow-hidden rounded-2xl">
          {filteredTickets.map((tk) => (
            <button
              key={tk.id}
              type="button"
              onClick={() => openDetail(tk.id)}
              className="flex w-full flex-wrap items-center justify-between gap-3 px-4 py-3.5 text-start transition hover:bg-[var(--glass-chip-fill)]"
            >
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-bold text-[var(--ubma-blue)]">
                    {tk.ticket_number}
                  </span>
                  <span className="font-mono text-xs text-[var(--text-secondary)]">
                    {tk.room_code ?? roomCodeMap.get(tk.room_id) ?? ""}
                  </span>
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                      tk.urgency === "critique"
                        ? "bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]"
                        : "bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]"
                    }`}
                  >
                    {formatUrgency(tk.urgency, locale)}
                  </span>
                  {tk.exam_escalation_flag ? (
                    <span className="rounded bg-[var(--ubma-crimson-soft)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--ubma-crimson)]">
                      Examen ≤ 4h
                    </span>
                  ) : null}
                  {tk.is_blocking ? (
                    <span className="inline-flex items-center gap-1 rounded bg-[var(--ubma-crimson-soft)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--ubma-crimson)]">
                      <ShieldAlert className="h-3 w-3" />
                      BLOQUANT (RG-14)
                    </span>
                  ) : null}
                  {tk.is_recurring_alert ? (
                    <span className="inline-flex items-center gap-1 rounded bg-[var(--ubma-crimson-strong)] px-2 py-0.5 text-[10px] font-semibold text-white">
                      <Flame className="h-3 w-3" />
                      Panne récurrente (3+ en 30j)
                    </span>
                  ) : null}
                  {(tk.escalation_level ?? 0) > 0 ? (
                    <span className="rounded bg-[var(--ubma-gold-strong)] px-1.5 py-0.5 text-[10px] font-semibold text-white">
                      Escalade N{tk.escalation_level}
                    </span>
                  ) : null}
                  {tk.due_at ? (
                    <span className="tabular-nums font-mono text-[10px] text-[var(--text-muted)]">
                      SLA: {formatAlgiersDateTime(tk.due_at)}
                    </span>
                  ) : null}
                </div>
                <p className="truncate text-sm font-medium text-[var(--text-primary)]">
                  {tk.description}
                </p>
              </div>

              <div className="tabular-nums flex items-center gap-3">
                <span className="font-mono text-xs text-[var(--text-secondary)]">
                  {tk.progress_pct}%
                </span>
                <span className="rounded-lg bg-[var(--glass-chip-fill)] px-2.5 py-1 text-xs font-semibold text-[var(--text-primary)]">
                  {formatMaintenanceStatus(tk.status, locale)}
                </span>
              </div>
            </button>
          ))}
        </div>
      )}

      {declareOpen ? (
        <div
          className="fixed inset-0 z-[var(--z-modal)] flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
        >
          <div className="lg-modal max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-3xl p-5 sm:p-6">
            <div className="flex items-center justify-between border-b border-[var(--glass-border-subtle)] pb-3">
              <div className="flex items-center gap-2">
                <Wrench className="h-4 w-4 text-[var(--ubma-crimson)]" />
                <h2 className="font-display text-base font-bold text-[var(--text-primary)]">
                  {t("maintDeclareBtn").replace(/^\+\s*/, "")}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setDeclareOpen(false)}
                className="flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-muted)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleSubmitTicket} className="mt-4 space-y-4">
              <div className="space-y-1">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">
                  {t("bookingTargetRoom")}
                </label>
                <select
                  value={roomId}
                  onChange={(e) => setRoomId(e.target.value)}
                  required
                  className="min-h-[42px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs text-[var(--text-primary)]"
                >
                  {cachedRooms.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.code} — {r.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">
                  Photo
                </label>
                <label className="flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-[var(--glass-border-specular)] px-3 text-xs text-[var(--text-secondary)]">
                  <Camera className="h-4 w-4 text-[var(--ubma-blue)]" />
                  <span>{photoFile ? photoFile.name : "JPG / PNG / WebP"}</span>
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    capture="environment"
                    onChange={(e) => setPhotoFile(e.target.files?.[0] ?? null)}
                    className="hidden"
                  />
                </label>
              </div>

              <div className="flex justify-end">
                <button
                  type="button"
                  disabled={!roomId || analyzing}
                  onClick={handleAnalyzeAi}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl bg-[var(--ubma-blue-strong)] px-3.5 text-xs font-semibold text-white disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>{analyzing ? "…" : t("maintAnalyzeAi")}</span>
                </button>
              </div>

              {triage ? (
                <div
                  className={`space-y-1.5 rounded-xl border p-3 text-xs ${
                    triage.exam_escalation_flag
                      ? "border-[var(--ubma-crimson)] bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]"
                      : "border-[var(--ubma-blue)] bg-[var(--ubma-blue-soft)] text-[var(--text-primary)]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px] font-semibold">
                    <span>
                      IA ({triage.provider === "llm" ? "Gemini Vision" : "Fallback"}) ·{" "}
                      {triage.fault_category.toUpperCase()} · {formatUrgency(triage.urgency, locale)}
                    </span>
                    <span className="tabular-nums">
                      {triage.r7_estimated_cost} DZD ({triage.r7_budget_precheck})
                    </span>
                  </div>
                  {triage.exam_escalation_flag ? (
                    <div className="flex items-start gap-2 font-semibold">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                      <span>{triage.description_fr}</span>
                    </div>
                  ) : null}
                </div>
              ) : null}

              <div className="space-y-1">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">
                  Description
                </label>
                <textarea
                  rows={3}
                  required
                  minLength={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent p-3 text-xs text-[var(--text-primary)]"
                />
              </div>

              <div className="space-y-1">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">
                  Urgence
                </label>
                <select
                  value={urgency}
                  onChange={(e) =>
                    setUrgency(e.target.value as MaintenanceUrgency)
                  }
                  className="min-h-[42px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs text-[var(--text-primary)]"
                >
                  {(["basse", "moyenne", "haute", "critique"] as MaintenanceUrgency[]).map(
                    (u) => (
                      <option key={u} value={u}>
                        {formatUrgency(u, locale)}
                      </option>
                    ),
                  )}
                </select>
              </div>

              <div className="space-y-1">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">
                  Bien d&apos;inventaire (R7 · optionnel)
                </label>
                <select
                  value={inventoryItemId}
                  onChange={(e) => setInventoryItemId(e.target.value)}
                  className="min-h-[42px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs text-[var(--text-primary)]"
                >
                  <option value="">Aucun bien spécifique</option>
                  {inventoryItems.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.inventory_number} · {item.designation} ({item.condition})
                    </option>
                  ))}
                </select>
              </div>

              <label className="flex items-center gap-2.5 rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-subtle)] px-3 py-2.5 text-xs font-medium text-[var(--text-primary)]">
                <input
                  type="checkbox"
                  checked={isBlocking}
                  onChange={(e) => setIsBlocking(e.target.checked)}
                  className="h-4 w-4 accent-[var(--ubma-crimson)]"
                />
                <span>Intervention bloquante — interdit toute réservation (RG-14)</span>
              </label>

              {errorMsg ? (
                <p className="rounded-xl bg-[var(--ubma-crimson-soft)] px-3 py-2 text-xs text-[var(--ubma-crimson)]">
                  {errorMsg}
                </p>
              ) : null}

              <button
                type="submit"
                disabled={submitting}
                className="min-h-[44px] w-full rounded-xl bg-[var(--ubma-crimson-strong)] text-xs font-semibold text-white disabled:opacity-50"
              >
                {submitting ? "…" : t("maintSubmitTicket")}
              </button>
            </form>
          </div>
        </div>
      ) : null}

      {selectedTicket ? (
        <div
          className="fixed inset-0 z-[var(--z-modal)] flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
        >
          <div className="lg-modal max-h-[90vh] w-full max-w-2xl space-y-5 overflow-y-auto rounded-3xl p-6">
            <div className="flex items-start justify-between gap-2 border-b border-[var(--glass-border-subtle)] pb-3">
              <div>
                <span className="font-mono text-xs font-bold text-[var(--ubma-blue)]">
                  {selectedTicket.ticket_number}
                </span>
                <h2 className="mt-1 text-base font-semibold text-[var(--text-primary)]">
                  {selectedTicket.description}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSelectedTicket(null)}
                className="flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-muted)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="grid grid-cols-5 gap-1.5">
              {W2_STEPS.map((step) => {
                const reached = selectedTicket.timeline.some(
                  (tl) => tl.step === step,
                );
                return (
                  <div
                    key={step}
                    className={`rounded-xl border px-2 py-2 text-center text-[11px] font-semibold ${
                      reached
                        ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                        : "border-[var(--glass-border-subtle)] text-[var(--text-muted)]"
                    }`}
                  >
                    {formatMaintenanceStatus(step, locale)}
                  </div>
                );
              })}
            </div>

            {canUpdateProgress ? (
              <div className="space-y-4 border-t border-[var(--glass-border-subtle)] pt-4">
                {canManage ? (
                  <>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                      <select
                        value={planProvider}
                        onChange={(e) =>
                          setPlanProvider(e.target.value as MaintenanceProviderType)
                        }
                        className="min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-2.5 text-xs"
                      >
                        <option value="interne">Interne</option>
                        <option value="externe">Externe</option>
                      </select>
                      <input
                        type="text"
                        value={planProviderName}
                        onChange={(e) => setPlanProviderName(e.target.value)}
                        placeholder="Prestataire"
                        className="min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-2.5 text-xs"
                      />
                      <input
                        type="number"
                        value={planQuote}
                        onChange={(e) => setPlanQuote(e.target.value)}
                        placeholder="Devis DZD"
                        className="tabular-nums min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-2.5 text-xs"
                      />
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={handlePlan}
                        className="min-h-[38px] rounded-xl bg-[var(--ubma-blue-strong)] px-3.5 text-xs font-semibold text-white"
                      >
                        {t("maintPlanBtn")}
                      </button>
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={handleBudgetCheck}
                        className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl bg-[var(--ubma-gold-strong)] px-3.5 text-xs font-semibold text-white"
                      >
                        <Coins className="h-3.5 w-3.5" />
                        {t("maintBudgetBtn")}
                        {selectedTicket.r7_budget_status
                          ? ` (${selectedTicket.r7_budget_status})`
                          : ""}
                      </button>
                    </div>
                  </>
                ) : null}

                <div className="grid grid-cols-1 items-center gap-2 border-t border-[var(--glass-border-subtle)] pt-3 sm:grid-cols-4">
                  <select
                    value={progressStatus}
                    onChange={(e) =>
                      setProgressStatus(
                        e.target.value as "en_cours" | "resolu" | "cloture",
                      )
                    }
                    className="min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-2.5 text-xs"
                  >
                    <option value="en_cours">En cours</option>
                    <option value="resolu">Résolu</option>
                    <option value="cloture">Clôturé</option>
                  </select>
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={progressPct}
                    onChange={(e) => setProgressPct(Number(e.target.value))}
                    className="accent-[var(--ubma-emerald)]"
                  />
                  <input
                    type="number"
                    value={finalCost}
                    onChange={(e) => setFinalCost(e.target.value)}
                    placeholder="Coût final DZD"
                    className="tabular-nums min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-transparent px-2.5 text-xs"
                  />
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={handleProgressUpdate}
                    className="min-h-[38px] rounded-xl bg-[var(--ubma-emerald-strong)] px-3 text-xs font-semibold text-white"
                  >
                    {t("maintProgressBtn")}
                  </button>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}

export default function MaintenancePage() {
  return (
    <Suspense fallback={<div className="lg-panel rounded-2xl p-6">…</div>}>
      <MaintenanceInner />
    </Suspense>
  );
}
