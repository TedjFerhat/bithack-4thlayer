"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Clock,
  Radio,
  Wrench,
} from "lucide-react";
import { useWorkspace } from "@/components/shell/workspace-context";
import {
  getCalendarApi,
  getPropertyUnitsApi,
  type CalendarEventOut,
  type MaintenanceRoomOut,
  type PropertyUnitOut,
  type ReservationUsageType,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { useCalendarSse } from "@/lib/use-calendar-sse";

type CalendarViewMode = "day" | "week" | "month";

const LEGEND_ITEMS = [
  {
    key: "cours_regulier",
    label: "Cours régulier",
    dot: "bg-[var(--ubma-blue)]",
    border: "border-s-4 border-s-[var(--ubma-blue)]",
  },
  {
    key: "examen",
    label: "Examen",
    dot: "bg-[var(--ubma-gold)]",
    border: "border-s-4 border-s-[var(--ubma-gold)]",
  },
  {
    key: "en_arbitrage",
    label: "En arbitrage / En attente",
    dot: "bg-[var(--ubma-gold)]",
    border: "border border-dashed border-[var(--ubma-gold)]",
  },
  {
    key: "evenement",
    label: "Événement",
    dot: "bg-indigo-400",
    border: "border-s-4 border-s-indigo-400",
  },
  {
    key: "reunion",
    label: "Réunion",
    dot: "bg-cyan-400",
    border: "border-s-4 border-s-cyan-400",
  },
  {
    key: "usage_libre",
    label: "Usage libre",
    dot: "bg-[var(--ubma-emerald)]",
    border: "border-s-4 border-s-[var(--ubma-emerald)]",
  },
  {
    key: "maintenance",
    label: "Maintenance",
    dot: "bg-[var(--ubma-crimson)]",
    border: "border-s-4 border-s-[var(--ubma-crimson)]",
  },
];

function computeWindow(
  anchor: Date,
  mode: CalendarViewMode,
): { start: Date; end: Date } {
  const base = new Date(anchor);
  base.setHours(0, 0, 0, 0);

  if (mode === "day") {
    const end = new Date(base);
    end.setDate(end.getDate() + 1);
    return { start: base, end };
  }

  if (mode === "week") {
    const day = base.getDay();
    const diff = day === 0 ? -6 : 1 - day;
    base.setDate(base.getDate() + diff);
    const end = new Date(base);
    end.setDate(end.getDate() + 7);
    return { start: base, end };
  }

  const start = new Date(base.getFullYear(), base.getMonth(), 1);
  const end = new Date(base.getFullYear(), base.getMonth() + 1, 1);
  return { start, end };
}

function eventAccentClass(ev: CalendarEventOut): string {
  if (ev.status === "en_arbitrage" || ev.status === "demandee") {
    return "border border-dashed border-[var(--ubma-gold)] bg-[var(--ubma-gold-soft)]";
  }
  switch (ev.usage_type) {
    case "cours_regulier":
      return "border-s-4 border-s-[var(--ubma-blue)] bg-[var(--ubma-blue-soft)]";
    case "examen":
      return "border-s-4 border-s-[var(--ubma-gold)] bg-[var(--ubma-gold-soft)]";
    case "usage_libre":
      return "border-s-4 border-s-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)]";
    case "evenement":
      return "border-s-4 border-s-indigo-400 bg-indigo-500/15";
    default:
      return "border-s-4 border-s-cyan-400 bg-cyan-500/15";
  }
}

export default function CalendarPage() {
  const { accessToken } = useAuth();
  const { t } = useI18n();
  const { cachedRooms, bookingVersion } = useWorkspace();

  const [viewMode, setViewMode] = useState<CalendarViewMode>("week");
  const [anchorDate, setAnchorDate] = useState<Date | null>(null);
  const [buildings, setBuildings] = useState<PropertyUnitOut[]>([]);
  const [buildingId, setBuildingId] = useState("");
  const [roomId, setRoomId] = useState("");
  const [usageType, setUsageType] = useState("");
  const [events, setEvents] = useState<CalendarEventOut[]>([]);
  const [maintenanceRooms, setMaintenanceRooms] = useState<
    MaintenanceRoomOut[]
  >([]);
  const [liveFlash, setLiveFlash] = useState<string | null>(null);

  useEffect(() => {
    queueMicrotask(() => {
      setAnchorDate(new Date());
    });
  }, []);

  const windowRange = useMemo(
    () => (anchorDate ? computeWindow(anchorDate, viewMode) : null),
    [anchorDate, viewMode],
  );

  useEffect(() => {
    getPropertyUnitsApi("batiment")
      .then(setBuildings)
      .catch(() => setBuildings([]));
  }, []);

  const fetchCalendar = useCallback(async () => {
    if (!windowRange) return;
    try {
      const data = await getCalendarApi({
        start: windowRange.start.toISOString(),
        end: windowRange.end.toISOString(),
        building_id: buildingId || undefined,
        room_id: roomId || undefined,
        usage_type: usageType || undefined,
      });
      setEvents(data.events);
      setMaintenanceRooms(data.maintenance_rooms);
    } catch {
      return;
    }
  }, [windowRange, buildingId, roomId, usageType]);

  useEffect(() => {
    queueMicrotask(() => {
      void fetchCalendar();
    });
  }, [fetchCalendar, bookingVersion]);

  const { connected } = useCalendarSse(accessToken, (eventType) => {
    setLiveFlash(eventType);
    fetchCalendar();
    window.setTimeout(() => setLiveFlash(null), 3200);
  });

  function shiftAnchor(delta: number) {
    setAnchorDate((prev) => {
      const next = new Date(prev ?? Date.now());
      if (viewMode === "day") next.setDate(next.getDate() + delta);
      else if (viewMode === "week") next.setDate(next.getDate() + delta * 7);
      else next.setMonth(next.getMonth() + delta);
      return next;
    });
  }

  const groupedByDay = useMemo(() => {
    const map = new Map<string, CalendarEventOut[]>();
    for (const ev of events) {
      const dayKey = ev.start_time.slice(0, 10);
      const list = map.get(dayKey) ?? [];
      list.push(ev);
      map.set(dayKey, list);
    }
    return Array.from(map.entries()).sort(([a], [b]) => a.localeCompare(b));
  }, [events]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[var(--text-primary)]">
            {t("calendarTitle")}
          </h1>
          <p className="tabular-nums text-xs text-[var(--text-secondary)]">
            {windowRange
              ? `${windowRange.start.toISOString().slice(0, 10)} → ${windowRange.end.toISOString().slice(0, 10)}`
              : "—"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {liveFlash ? (
            <span
              aria-live="polite"
              className="rounded-xl bg-[var(--ubma-emerald-soft)] px-3 py-1.5 text-xs font-semibold text-[var(--ubma-emerald)]"
            >
              {t("calendarLiveFlash")} ({liveFlash})
            </span>
          ) : null}

          <span
            className={`lg-chip inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-mono text-xs font-semibold ${
              connected
                ? "border-[var(--ubma-emerald)] text-[var(--ubma-emerald)]"
                : "text-[var(--text-muted)]"
            }`}
          >
            <Radio className={`h-3.5 w-3.5 ${connected ? "animate-pulse" : ""}`} />
            {connected ? t("calendarLiveConnected") : t("calendarLiveConnecting")}
          </span>
        </div>
      </div>

      <section className="lg-panel flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
        <div className="flex flex-wrap items-center gap-1.5">
          {(["day", "week", "month"] as CalendarViewMode[]).map((mode) => (
            <button
              key={mode}
              type="button"
              onClick={() => setViewMode(mode)}
              className={`lg-chip min-h-[38px] rounded-xl px-3.5 text-xs font-semibold transition ${
                viewMode === mode
                  ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              {mode === "day"
                ? t("calendarDay")
                : mode === "week"
                  ? t("calendarWeek")
                  : t("calendarMonth")}
            </button>
          ))}

          <div className="ms-2 flex items-center gap-1">
            <button
              type="button"
              onClick={() => shiftAnchor(-1)}
              aria-label="Prev"
              className="lg-chip flex h-9 w-9 items-center justify-center rounded-xl text-[var(--text-secondary)]"
            >
              <ChevronLeft className="h-4 w-4 rtl:rotate-180" />
            </button>
            <button
              type="button"
              onClick={() => shiftAnchor(1)}
              aria-label="Next"
              className="lg-chip flex h-9 w-9 items-center justify-center rounded-xl text-[var(--text-secondary)]"
            >
              <ChevronRight className="h-4 w-4 rtl:rotate-180" />
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={buildingId}
            onChange={(e) => setBuildingId(e.target.value)}
            className="min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs text-[var(--text-primary)]"
          >
            <option value="">{t("filterAllBuildings")}</option>
            {buildings.map((b) => (
              <option key={b.id} value={b.id}>
                {b.code}
              </option>
            ))}
          </select>

          <select
            value={roomId}
            onChange={(e) => setRoomId(e.target.value)}
            className="min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs text-[var(--text-primary)]"
          >
            <option value="">{t("navRooms")}</option>
            {cachedRooms.map((r) => (
              <option key={r.id} value={r.id}>
                {r.code}
              </option>
            ))}
          </select>

          <select
            value={usageType}
            onChange={(e) => setUsageType(e.target.value)}
            className="min-h-[38px] rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs text-[var(--text-primary)]"
          >
            <option value="">{t("filterAllTypes")}</option>
            {(
              [
                "cours_regulier",
                "examen",
                "evenement",
                "reunion",
                "usage_libre",
              ] as ReservationUsageType[]
            ).map((u) => (
              <option key={u} value={u}>
                {u}
              </option>
            ))}
          </select>
        </div>
      </section>

      <section className="lg-chip flex flex-wrap items-center gap-3 rounded-2xl px-4 py-3">
        <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-muted)]">
          {t("calendarLegendTitle")}:
        </span>
        {LEGEND_ITEMS.map((item) => (
          <span
            key={item.key}
            className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)]"
          >
            <span className={`h-2.5 w-2.5 rounded-full ${item.dot}`} />
            {item.label}
          </span>
        ))}
      </section>

      {maintenanceRooms.length > 0 ? (
        <section className="maintenance-hatch flex flex-wrap items-center gap-2 rounded-2xl border border-[var(--ubma-crimson)] px-4 py-3">
          <Wrench className="h-4 w-4 text-[var(--ubma-crimson)]" />
          <span className="text-xs font-semibold text-[var(--ubma-crimson)]">
            {t("calendarMaintenanceRooms")}:
          </span>
          {maintenanceRooms.map((mr) => (
            <span
              key={mr.room_id}
              className="rounded-lg bg-[var(--ubma-crimson-soft)] px-2.5 py-1 font-mono text-xs font-semibold text-[var(--ubma-crimson)]"
            >
              {mr.room_code}
            </span>
          ))}
        </section>
      ) : null}

      {groupedByDay.length === 0 ? (
        <div className="lg-panel rounded-2xl p-10 text-center text-sm text-[var(--text-muted)]">
          {t("calendarNoEvents")}
        </div>
      ) : (
        <div className="space-y-4">
          {groupedByDay.map(([dayKey, dayEvents]) => (
            <section key={dayKey} className="lg-panel rounded-2xl p-4">
              <div className="mb-3 flex items-center justify-between border-b border-[var(--glass-border-subtle)] pb-2">
                <h2 className="tabular-nums font-mono text-sm font-semibold text-[var(--text-primary)]">
                  {dayKey}
                </h2>
                <span className="tabular-nums font-mono text-xs text-[var(--text-muted)]">
                  {dayEvents.length}
                </span>
              </div>

              <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2 xl:grid-cols-3">
                {dayEvents.map((ev) => (
                  <article
                    key={ev.id}
                    className={`rounded-xl px-3.5 py-2.5 ${eventAccentClass(ev)}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-[var(--text-primary)]">
                        {ev.room_code}
                      </span>
                      <span className="tabular-nums inline-flex items-center gap-1 font-mono text-[11px] text-[var(--text-secondary)]">
                        <Clock className="h-3 w-3" />
                        {ev.start_time.slice(11, 16)}–{ev.end_time.slice(11, 16)}
                      </span>
                    </div>
                    <p className="mt-1 truncate text-xs font-medium text-[var(--text-primary)]">
                      {ev.motif}
                    </p>
                    <div className="mt-1.5 flex items-center justify-between font-mono text-[10px] text-[var(--text-muted)]">
                      <span>{ev.usage_type}</span>
                      <span>{ev.status}</span>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
