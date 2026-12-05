"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Compass, Gauge, Plus, QrCode, Sparkles } from "lucide-react";
import { BlocRoomDrawer } from "@/components/map/bloc-room-drawer";
import { CampusMapbox } from "@/components/map/campus-mapbox";
import { RoomFormModal } from "@/components/map/room-form-modal";
import { QrCodeModal } from "@/components/qr/qr-code-modal";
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

export default function CampusMapPage() {
  const { user } = useAuth();
  const { t, locale } = useI18n();
  const {
    openBookingDrawer,
    openCopilot,
    refreshWorkspaceRooms,
    bookingVersion,
  } = useWorkspace();

  const [buildings, setBuildings] = useState<PropertyUnitOut[]>([]);
  const [rooms, setRooms] = useState<RoomOut[]>([]);
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [selectedBlocCode, setSelectedBlocCode] =
    useState<BuildingAnchorCode | null>(null);

  const [roomModalOpen, setRoomModalOpen] = useState(false);
  const [modalBuildingId, setModalBuildingId] = useState<string | undefined>(
    undefined,
  );
  const [editRoom, setEditRoom] = useState<RoomOut | null>(null);

  const [qrState, setQrState] = useState<{
    title: string;
    codeLabel: string;
    subtitle?: string;
    qrValue: string;
  } | null>(null);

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

  function openMobileCampusQr() {
    const origin =
      typeof window !== "undefined"
        ? window.location.origin
        : "http://localhost:3000";
    setQrState({
      title: t("navCampus"),
      codeLabel: "CAMPUS-3D",
      subtitle: t("brandSubtitle"),
      qrValue: `${origin}/campus`,
    });
  }

  return (
    <div className="relative h-[calc(100dvh-4.1rem)] min-h-[560px] w-full">
      <CampusMapbox
        theme="light"
        locale={locale}
        buildings={buildings}
        rooms={rooms}
        selectedBlocCode={selectedBlocCode}
        onSelectBloc={(code) => setSelectedBlocCode(code)}
        missingTokenMessage={t("mapboxMissingToken")}
        fullBleed
      />

      <div className="pointer-events-none absolute inset-x-4 top-4 z-[var(--z-dock)] flex flex-wrap items-center justify-between gap-2">
        <div className="lg-panel pointer-events-auto inline-flex flex-wrap items-center gap-1 rounded-2xl p-1">
          <button
            type="button"
            onClick={() => setSelectedBlocCode(null)}
            className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-xl px-3 text-xs font-semibold transition ${
              selectedBlocCode === null
                ? "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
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
                className={`min-h-[34px] rounded-xl px-2.5 text-xs font-medium transition ${
                  active
                    ? "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {pillLabel}
              </button>
            );
          })}

          {latencyMs !== null ? (
            <span className="tabular-nums inline-flex min-h-[34px] items-center gap-1 border-s border-[var(--glass-border-subtle)] ps-2.5 pe-2 font-mono text-[11px] font-semibold text-[var(--ubma-emerald)]">
              <Gauge className="h-3.5 w-3.5" />
              {rooms.length} · {latencyMs} ms
            </span>
          ) : null}
        </div>

        <div className="pointer-events-auto flex items-center gap-2">
          <button
            type="button"
            onClick={openCopilot}
            className="lg-panel inline-flex min-h-[40px] items-center gap-1.5 rounded-xl px-3.5 text-xs font-semibold text-[var(--ubma-emerald)] transition hover:border-[var(--ubma-emerald)]"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>Recherche IA</span>
          </button>
          <button
            type="button"
            onClick={openMobileCampusQr}
            className="lg-panel inline-flex min-h-[40px] items-center gap-1.5 rounded-xl px-3.5 text-xs font-semibold text-[var(--ubma-blue)] transition hover:border-[var(--ubma-blue)]"
          >
            <QrCode className="h-4 w-4" />
            <span>{t("qrMobileMapBtn")}</span>
          </button>

          {canManageRooms ? (
            <button
              type="button"
              onClick={() => {
                setEditRoom(null);
                setModalBuildingId(selectedBlocUnit?.id ?? buildings[0]?.id);
                setRoomModalOpen(true);
              }}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-xs font-semibold text-white shadow-lg transition hover:opacity-95"
            >
              <Plus className="h-4 w-4" />
              <span>{t("addRoom").replace(/^\+\s*/, "")}</span>
            </button>
          ) : null}
        </div>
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
            onOpenRoomQr={(room) => {
              const origin =
                typeof window !== "undefined"
                  ? window.location.origin
                  : "http://localhost:3000";
              setQrState({
                title: room.name,
                codeLabel: room.code,
                subtitle: `${t("floorLabel")} ${room.floor_level} · ${room.max_capacity} ${t("capacityLabel")}`,
                qrValue: `${origin}/passport/${room.qr_passport_token}`,
              });
            }}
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

      <QrCodeModal
        open={Boolean(qrState)}
        title={qrState?.title ?? ""}
        codeLabel={qrState?.codeLabel ?? ""}
        subtitle={qrState?.subtitle}
        qrValue={qrState?.qrValue ?? ""}
        downloadLabel={t("qrDownloadPng")}
        printLabel={t("qrPrintPoster")}
        onClose={() => setQrState(null)}
      />
    </div>
  );
}
