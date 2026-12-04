"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { searchRoomsApi, type RoomOut } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  BookingDrawer,
  type BookingPrefill,
} from "@/components/reservations/booking-drawer";

interface WorkspaceContextValue {
  openBookingDrawer: (prefill?: BookingPrefill | null) => void;
  openCopilot: () => void;
  cachedRooms: RoomOut[];
  refreshWorkspaceRooms: () => Promise<void>;
  bookingVersion: number;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function WorkspaceProvider({
  children,
  onOpenCopilot,
}: {
  children: ReactNode;
  onOpenCopilot: () => void;
}) {
  const { accessToken } = useAuth();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [prefill, setPrefill] = useState<BookingPrefill | null>(null);
  const [cachedRooms, setCachedRooms] = useState<RoomOut[]>([]);
  const [bookingVersion, setBookingVersion] = useState(0);

  const refreshWorkspaceRooms = useCallback(async () => {
    if (!accessToken) return;
    try {
      const res = await searchRoomsApi({});
      setCachedRooms(res.data.items);
    } catch {
      return;
    }
  }, [accessToken]);

  useEffect(() => {
    queueMicrotask(() => {
      void refreshWorkspaceRooms();
    });
  }, [refreshWorkspaceRooms]);

  const openBookingDrawer = useCallback((nextPrefill?: BookingPrefill | null) => {
    setPrefill(nextPrefill ?? null);
    setDrawerOpen(true);
  }, []);

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      openBookingDrawer,
      openCopilot: onOpenCopilot,
      cachedRooms,
      refreshWorkspaceRooms,
      bookingVersion,
    }),
    [
      openBookingDrawer,
      onOpenCopilot,
      cachedRooms,
      refreshWorkspaceRooms,
      bookingVersion,
    ],
  );

  return (
    <WorkspaceContext.Provider value={value}>
      {children}
      <BookingDrawer
        open={drawerOpen}
        prefill={prefill}
        rooms={cachedRooms}
        onClose={() => setDrawerOpen(false)}
        onSuccess={() => setBookingVersion((v) => v + 1)}
      />
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used inside WorkspaceProvider");
  }
  return ctx;
}
