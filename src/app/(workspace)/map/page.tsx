"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Compass, Gauge, Plus } from "lucide-react";
import { BlocRoomDrawer } from "@/components/map/bloc-room-drawer";
import { CampusMapbox } from "@/components/map/campus-mapbox";
import { RoomFormModal } from "@/components/map/room-form-modal";
import { useWorkspace } from "@/components/shell/workspace-context";
import { BLOC_MAP_ANCHORS, type BuildingAnchorCode } from "@/config/campus-map";
import {
  getPropertyUnitsApi,
  searchRoomsApi,
  type PropertyUnitOut,
  type RoomOut,
} from "@/lib/api";
import { isGovernanceRole, useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";

export default function CampusMapPage() {
  const { user } = useAuth();
  const { t, locale } = useI18n();
  const { theme } = useTheme();
  const {
    openBookingDrawer,
    refreshWorkspaceRooms,
    bookingVersion,
  } = useWorkspace();

  const [buildings, setBuildings] = useState<PropertyUnitOut[]>([]);
  const [rooms, setRooms] = useState<RoomOut[]>([]);
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [selectedBlocCode, setSelectedBlocCode] = useState<
    BuildingAnchorCode | null
  >(null);

  const [roomModalOpen, setRoomModalOpen] = useState(false);
  const [modalBuildingId, setModalBuildingId] = useState<string | undefined>(
    undefined,
  );
  const [editRoom, setEditRoom] = useState<RoomOut | null>(null);

  const canManageRooms = isGovernanceRole(user?.role);

  const loadData = useCallback(async () => {
    try {
      const [unitsRes, roomsRes] = await Promise.all([
        getPropertyUnitsApi("batiment"),
        searchRoomsApi({}),
      ]);
      setBuildings(unitsRes);
      setRooms(roomsRes.data.items);
      setLatencyMs(roomsRes.latencyMs);
    } catch {
      return;
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void loadData();
    });
  }, [loadData, bookingVersion]);

  const selectedBlocUnit = useMemo(
    () =>
      selectedBlocCode
        ? (buildings.find((b) => b.code === selectedBlocCode) ?? null)
        : null,
    [buildings, selectedBlocCode],
  );

  function handleRoomsMutated() {
    void loadData();
    void refreshWorkspaceRooms();
  }

  return (
    <div className="relative h-[calc(100vh-7.5rem)] min-h-[560px] w-full">
      <CampusMapbox
        theme={theme}
        locale={locale}
        buildings={buildings}
        rooms={rooms}
        selectedBlocCode={selectedBlocCode}
        onSelectBloc={(code) => setSelectedBlocCode(code)}
        missingTokenMessage={t("mapboxMissingToken")}
      />

      <div className="pointer-events-none absolute inset-x-3 top-3 z-10 flex flex-wrap items-center justify-between gap-2">
        <div className="pointer-events-auto flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setSelectedBlocCode(null)}
            className={`lg-panel inline-flex min-h-[38px] items-center gap-1.5 rounded-xl px-3 text-xs font-semibold transition ${
              selectedBlocCode === null
                ? "border-[var(--ubma-emerald)] text-[var(--ubma-emerald)]"
                : "text-[var(--text-primary)]"
            }`}
          >
            <Compass className="h-3.5 w-3.5" />
            <span>{t("resetCampusView")}</span>
          </button>

          {BLOC_MAP_ANCHORS.map((anchor) => {
            const active = selectedBlocCode === anchor.code;
            const pillLabel =
              locale === "ar"
                ? anchor.nameAr
                : locale === "en"
                  ? anchor.nameEn
                  : anchor.name;
            return (
              <button
                key={anchor.code}
                type="button"
                onClick={() => setSelectedBlocCode(anchor.code)}
                className={`lg-panel min-h-[38px] rounded-xl px-3 font-mono text-xs font-semibold transition ${
                  active
                    ? "border-[var(--ubma-emerald)] text-[var(--ubma-emerald)]"
                    : "text-[var(--text-primary)]"
                }`}
              >
                {pillLabel}
              </button>
            );
          })}

          {latencyMs !== null ? (
            <span className="lg-panel tabular-nums inline-flex min-h-[38px] items-center gap-1.5 rounded-xl px-3 font-mono text-[11px] font-semibold text-[var(--ubma-emerald)]">
              <Gauge className="h-3.5 w-3.5" />
              {rooms.length} · {latencyMs} ms
            </span>
          ) : null}
        </div>

        {canManageRooms ? (
          <button
            type="button"
            onClick={() => {
              setEditRoom(null);
              setModalBuildingId(selectedBlocUnit?.id ?? buildings[0]?.id);
              setRoomModalOpen(true);
            }}
            className="pointer-events-auto inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-xs font-semibold text-white shadow-lg transition hover:opacity-95"
          >
            <Plus className="h-4 w-4" />
            <span>{t("addRoom").replace(/^\+\s*/, "")}</span>
          </button>
        ) : null}
      </div>

      <div className="pointer-events-none absolute inset-x-3 bottom-3 top-16 z-20 flex items-end justify-end md:inset-x-auto md:end-3 md:items-stretch">
        <div className="pointer-events-auto h-full max-h-full w-full md:w-auto">
          <BlocRoomDrawer
            bloc={selectedBlocUnit}
            rooms={rooms}
            canManageRooms={canManageRooms}
            onClose={() => setSelectedBlocCode(null)}
            onAddRoom={(bId) => {
              setEditRoom(null);
              setModalBuildingId(bId);
              setRoomModalOpen(true);
            }}
            onEditRoom={(room) => {
              setEditRoom(room);
              setModalBuildingId(room.building_id);
              setRoomModalOpen(true);
            }}
            onReserveRoom={(room) =>
              openBookingDrawer({
                roomId: room.id,
                roomCode: room.code,
                roomName: room.name,
                maxCapacity: room.max_capacity,
                requiredEquipment: room.equipment,
              })
            }
            onRoomsChanged={handleRoomsMutated}
          />
        </div>
      </div>

      <RoomFormModal
        open={roomModalOpen}
        buildings={buildings}
        initialBuildingId={modalBuildingId}
        editRoom={editRoom}
        onClose={() => setRoomModalOpen(false)}
        onSaved={handleRoomsMutated}
      />
    </div>
  );
}
