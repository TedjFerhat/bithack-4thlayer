"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  Accessibility,
  ArrowLeft,
  Monitor,
  Network,
  Projector,
  QrCode,
  Search,
  Users,
  Wind,
  X,
} from "lucide-react";
import { CampusMapbox } from "@/components/map/campus-mapbox";
import {
  BLOC_MAP_ANCHORS,
  DIPLOMA_PRESETS,
  type BuildingAnchorCode,
} from "@/config/campus-map";
import {
  fetchPublicCampusRoomsApi,
  type EquipmentKey,
  type PropertyUnitOut,
  type PublicCampusRoomOut,
  type RoomOut,
} from "@/lib/api";
import { formatRoomStatus, formatSpaceType } from "@/lib/formatters";
import { useI18n, type Locale } from "@/lib/i18n";

const EQUIPMENT_ICONS: {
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

export default function CampusMobilePage() {
  const { t, locale, setLocale } = useI18n();
  const router = useRouter();

  const [allRooms, setAllRooms] = useState<PublicCampusRoomOut[]>([]);
  const [query, setQuery] = useState("");
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [selectedDiploma, setSelectedDiploma] = useState("");
  const [selectedBlocCode, setSelectedBlocCode] =
    useState<BuildingAnchorCode | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);

  const loadRooms = useCallback(async () => {
    try {
      const data = await fetchPublicCampusRoomsApi();
      setAllRooms(data);
    } catch {
      return;
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void loadRooms();
    });
  }, [loadRooms]);

  const syntheticBuildings = useMemo<PropertyUnitOut[]>(
    () =>
      BLOC_MAP_ANCHORS.map((anchor) => ({
        id: anchor.code,
        parent_id: null,
        type: "batiment",
        code: anchor.code,
        name: anchor.name,
      })),
    [],
  );

  const syntheticRooms = useMemo<RoomOut[]>(
    () =>
      allRooms.map((r) => ({
        id: r.id,
        code: r.code,
        name: r.name,
        unit_id: r.building_code,
        building_id: r.building_code,
        floor_level: r.floor_level,
        space_type: r.space_type,
        nominal_capacity: r.max_capacity,
        max_capacity: r.max_capacity,
        equipment: r.equipment,
        diploma_programs: r.diploma_programs,
        responsible_user_id: null,
        status: r.status,
        qr_passport_token: r.qr_passport_token,
      })),
    [allRooms],
  );

  const matchingRooms = useMemo(() => {
    const qNorm = query.trim().toLowerCase();
    return allRooms.filter((r) => {
      if (selectedDiploma && !r.diploma_programs.includes(selectedDiploma)) {
        return false;
      }
      if (selectedBlocCode && r.building_code !== selectedBlocCode) {
        return false;
      }
      if (!qNorm) return true;
      const haystack = [
        r.code,
        r.name,
        r.building_code,
        r.building_name,
        ...r.diploma_programs,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(qNorm);
    });
  }, [allRooms, query, selectedDiploma, selectedBlocCode]);

  const dropdownResults = useMemo(() => {
    const qNorm = query.trim().toLowerCase();
    if (!qNorm || !dropdownOpen) return [];
    return allRooms
      .filter((r) => {
        const haystack = [
          r.code,
          r.name,
          r.building_code,
          r.building_name,
          ...r.diploma_programs,
        ]
          .join(" ")
          .toLowerCase();
        return haystack.includes(qNorm);
      })
      .slice(0, 8);
  }, [allRooms, query, dropdownOpen]);

  function focusBuilding(code: BuildingAnchorCode) {
    setDropdownOpen(false);
    setSelectedBlocCode(code);
    setSheetOpen(true);
  }

  const activeAnchor = selectedBlocCode
    ? (BLOC_MAP_ANCHORS.find((b) => b.code === selectedBlocCode) ?? null)
    : null;

  return (
    <main
      data-theme="dark"
      className="relative h-[100dvh] w-screen overflow-hidden bg-[#090a0e] text-[#f8fafc]"
    >
      <CampusMapbox
        theme="dark"
        locale={locale}
        buildings={syntheticBuildings}
        rooms={syntheticRooms}
        selectedBlocCode={selectedBlocCode}
        onSelectBloc={(code) => focusBuilding(code)}
        missingTokenMessage={t("mapboxMissingToken")}
        fullBleed
      />

      <div
        onPointerDown={(e) => e.stopPropagation()}
        onTouchStart={(e) => e.stopPropagation()}
        className="pointer-events-none absolute inset-x-3 top-3 z-30 mx-auto max-w-xl space-y-2"
      >
        <div className="lg-modal pointer-events-auto flex items-center gap-2 rounded-2xl px-3 py-2">
          <button
            type="button"
            onClick={() => {
              if (typeof window !== "undefined" && window.history.length > 1) {
                router.back();
              } else {
                router.push("/map");
              }
            }}
            aria-label="Retour"
            title="Retour"
            className="lg-chip flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-[var(--text-primary)] transition hover:border-[var(--ubma-emerald)]"
          >
            <ArrowLeft className="h-4 w-4" />
          </button>

          <img
            src="/ubmasys-logo.png"
            alt="UBMAsys"
            className="h-7 w-auto shrink-0 rounded bg-white/95 px-1 py-0.5 object-contain"
          />

          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 start-2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
            <input
              type="search"
              value={query}
              onFocus={() => {
                setDropdownOpen(true);
                void loadRooms();
              }}
              onChange={(e) => {
                setQuery(e.target.value);
                setDropdownOpen(true);
              }}
              placeholder={t("campusSearchPlaceholder")}
              className="min-h-[38px] w-full bg-transparent ps-7 pe-2 text-xs text-[var(--text-primary)] outline-none placeholder:text-[var(--text-muted)]"
            />
          </div>

          {query ? (
            <button
              type="button"
              onClick={() => {
                setQuery("");
                setDropdownOpen(false);
              }}
              aria-label="Clear"
              className="flex h-7 w-7 items-center justify-center rounded-lg text-[var(--text-muted)] hover:text-[var(--text-primary)]"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          ) : null}

          <div className="flex items-center gap-0.5">
            {(["fr", "ar", "en"] as Locale[]).map((code) => (
              <button
                key={code}
                type="button"
                onClick={() => setLocale(code)}
                className={`min-h-[30px] rounded-lg px-1.5 font-mono text-[10px] font-semibold uppercase ${
                  locale === code
                    ? "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                    : "text-[var(--text-muted)]"
                }`}
              >
                {code}
              </button>
            ))}
          </div>
        </div>

        {dropdownOpen && query.trim().length > 0 ? (
          <div className="lg-menu pointer-events-auto max-h-64 divide-y divide-[var(--glass-border-subtle)] overflow-y-auto rounded-2xl">
            {dropdownResults.length === 0 ? (
              <p className="px-4 py-3 text-xs text-[var(--text-muted)]">
                {t("campusNoResults")}
              </p>
            ) : (
              dropdownResults.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    focusBuilding(item.building_code as BuildingAnchorCode);
                  }}
                  className="flex w-full items-center justify-between gap-2 px-3.5 py-2.5 text-start text-xs hover:bg-[var(--glass-chip-fill)]"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono font-bold text-[var(--ubma-emerald)]">
                        {item.code}
                      </span>
                      <span className="truncate font-medium text-[var(--text-primary)]">
                        {item.name}
                      </span>
                    </div>
                    {item.diploma_programs.length > 0 ? (
                      <p className="mt-0.5 truncate text-[10px] text-[var(--ubma-blue)]">
                        {item.diploma_programs.join(" · ")}
                      </p>
                    ) : null}
                  </div>
                  <span className="shrink-0 text-[11px] text-[var(--text-muted)]">
                    {item.building_name}
                  </span>
                </button>
              ))
            )}
          </div>
        ) : null}

        <div className="no-scrollbar pointer-events-auto flex items-center gap-1.5 overflow-x-auto pb-1">
          {DIPLOMA_PRESETS.map((dip) => {
            const active = selectedDiploma === dip;
            return (
              <button
                key={dip}
                type="button"
                onClick={() => {
                  const next = active ? "" : dip;
                  setSelectedDiploma(next);
                  setDropdownOpen(false);
                  const firstMatch = allRooms.find((r) =>
                    r.diploma_programs.includes(dip),
                  );
                  if (next && firstMatch) {
                    setSelectedBlocCode(
                      firstMatch.building_code as BuildingAnchorCode,
                    );
                  }
                  setSheetOpen(true);
                }}
                className={`lg-panel shrink-0 rounded-xl px-3 py-1.5 text-[11px] font-semibold transition ${
                  active
                    ? "border-[var(--ubma-blue)] text-[var(--ubma-blue)]"
                    : "text-[var(--text-primary)]"
                }`}
              >
                {dip}
              </button>
            );
          })}

          {BLOC_MAP_ANCHORS.map((anchor) => {
            const active = selectedBlocCode === anchor.code;
            const label =
              locale === "ar"
                ? anchor.nameAr
                : locale === "en"
                  ? anchor.nameEn
                  : anchor.name;
            return (
              <button
                key={anchor.code}
                type="button"
                onClick={() => focusBuilding(anchor.code)}
                className={`lg-panel shrink-0 rounded-xl px-3 py-1.5 text-[11px] font-semibold transition ${
                  active
                    ? "border-[var(--ubma-emerald)] text-[var(--ubma-emerald)]"
                    : "text-[var(--text-primary)]"
                }`}
              >
                {label}
              </button>
            );
          })}
        </div>
      </div>

      <AnimatePresence>
        {sheetOpen ? (
          <motion.section
            initial={{ y: "100%" }}
            animate={{ y: 0 }}
            exit={{ y: "100%" }}
            transition={{ type: "spring", stiffness: 320, damping: 32 }}
            onPointerDown={(e) => e.stopPropagation()}
            onTouchStart={(e) => e.stopPropagation()}
            className="lg-modal fixed inset-x-0 bottom-0 z-40 mx-auto flex max-h-[56dvh] w-full max-w-xl flex-col rounded-t-3xl"
          >
            <div className="flex items-center justify-between border-b border-[var(--glass-border-subtle)] px-5 py-3.5">
              <div>
                <h2 className="font-display text-sm font-bold text-[var(--text-primary)]">
                  {activeAnchor
                    ? locale === "ar"
                      ? activeAnchor.nameAr
                      : locale === "en"
                        ? activeAnchor.nameEn
                        : activeAnchor.name
                    : selectedDiploma || "UBMAsys"}
                </h2>
                <p className="tabular-nums text-[11px] text-[var(--text-muted)]">
                  {matchingRooms.length}
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setSheetOpen(false);
                  setSelectedBlocCode(null);
                }}
                aria-label={t("cancel")}
                className="flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-muted)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 divide-y divide-[var(--glass-border-subtle)] overflow-y-auto px-5 py-2">
              {matchingRooms.length === 0 ? (
                <p className="py-8 text-center text-xs text-[var(--text-muted)]">
                  {t("campusNoResults")}
                </p>
              ) : (
                matchingRooms.map((room) => {
                  const isMaint = room.status === "maintenance";
                  const isOccupiedNow = !isMaint && Boolean(room.is_occupied_now);
                  return (
                    <div
                      key={room.id}
                      className="flex items-center justify-between gap-3 py-3"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-xs font-bold text-[var(--ubma-blue)]">
                            {room.code}
                          </span>
                          <span className="text-xs font-semibold text-[var(--text-primary)]">
                            {room.name}
                          </span>
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                              isMaint
                                ? "bg-[var(--ubma-crimson-soft)] text-[var(--ubma-crimson)]"
                                : isOccupiedNow
                                  ? "bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]"
                                  : "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                            }`}
                          >
                            {isOccupiedNow
                              ? "En cours"
                              : formatRoomStatus(room.status, locale)}
                          </span>
                        </div>

                        {isOccupiedNow && room.current_motif ? (
                          <p className="truncate text-[11px] font-medium text-[var(--ubma-gold)]">
                            {room.current_motif}
                            {room.current_requester_role
                              ? ` · ${room.current_requester_role}`
                              : ""}
                          </p>
                        ) : (room.today_reservations_count ?? 0) > 0 ? (
                          <p className="text-[11px] font-medium text-[var(--ubma-blue)]">
                            {room.today_reservations_count} séance
                            {(room.today_reservations_count ?? 0) > 1 ? "s" : ""}{" "}
                            aujourd&apos;hui
                          </p>
                        ) : null}

                        <div className="tabular-nums flex flex-wrap items-center gap-2.5 text-[11px] text-[var(--text-secondary)]">
                          <span>{formatSpaceType(room.space_type, locale)}</span>
                          <span>
                            {t("floorLabel")} {room.floor_level}
                          </span>
                          <span className="inline-flex items-center gap-1">
                            <Users className="h-3 w-3 text-[var(--text-muted)]" />
                            {room.max_capacity}
                          </span>
                          {EQUIPMENT_ICONS.filter(
                            (eq) => room.equipment[eq.key],
                          ).map((eq) => {
                            const Icon = eq.icon;
                            return (
                              <Icon
                                key={eq.key}
                                className="h-3 w-3 text-[var(--ubma-emerald)]"
                              />
                            );
                          })}
                        </div>
                      </div>

                      <Link
                        href={`/passport/${room.qr_passport_token}`}
                        className="inline-flex min-h-[36px] shrink-0 items-center gap-1.5 rounded-xl bg-[var(--ubma-emerald-strong)] px-3 text-[11px] font-semibold text-white"
                      >
                        <QrCode className="h-3.5 w-3.5" />
                        <span>{t("campusPassportLink")}</span>
                      </Link>
                    </div>
                  );
                })
              )}
            </div>
          </motion.section>
        ) : null}
      </AnimatePresence>
    </main>
  );
}
