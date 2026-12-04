"use client";

import { useEffect, useRef, useState } from "react";
import { getApiBaseUrl } from "@/lib/api";

const CALENDAR_EVENT_NAMES = [
  "reservation.created",
  "reservation.confirmed",
  "reservation.refused",
  "reservation.cancelled",
  "reservation.arbitrage_opened",
  "reservation.arbitrage_approved",
  "reservation.recurring_imported",
  "arbitrage.domino_executed",
  "room.maintenance_changed",
] as const;

export function useCalendarSse(
  accessToken: string | null,
  onMutation: (eventType: string) => void,
) {
  const [connected, setConnected] = useState(false);
  const [lastPulseAt, setLastPulseAt] = useState<number | null>(null);
  const onMutationRef = useRef(onMutation);

  useEffect(() => {
    onMutationRef.current = onMutation;
  }, [onMutation]);

  useEffect(() => {
    if (!accessToken) {
      return;
    }

    const url = `${getApiBaseUrl()}/calendar/stream?token=${encodeURIComponent(
      accessToken,
    )}`;
    const es = new EventSource(url);

    const handleConnected = () => setConnected(true);
    es.addEventListener("connected", handleConnected);
    es.onopen = () => setConnected(true);
    es.onerror = () => setConnected(false);

    const listeners: Array<{ name: string; fn: (e: Event) => void }> = [];
    for (const eventName of CALENDAR_EVENT_NAMES) {
      const fn = () => {
        setLastPulseAt(Date.now());
        onMutationRef.current(eventName);
      };
      es.addEventListener(eventName, fn);
      listeners.push({ name: eventName, fn });
    }

    return () => {
      es.removeEventListener("connected", handleConnected);
      for (const item of listeners) {
        es.removeEventListener(item.name, item.fn);
      }
      es.close();
      setConnected(false);
    };
  }, [accessToken]);

  return { connected: Boolean(accessToken) && connected, lastPulseAt };
}
