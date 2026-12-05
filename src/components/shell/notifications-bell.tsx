"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Bell, CheckCheck } from "lucide-react";
import {
  getNotificationsApi,
  markAllNotificationsReadApi,
  markNotificationReadApi,
  type NotificationOut,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

export function NotificationsBell() {
  const { accessToken } = useAuth();
  const { t } = useI18n();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<NotificationOut[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [markingAll, setMarkingAll] = useState(false);

  const loadNotifications = useCallback(async () => {
    if (!accessToken) return;
    try {
      const feed = await getNotificationsApi();
      setItems(feed.items);
      setUnreadCount(feed.unread_count);
    } catch {
      return;
    }
  }, [accessToken]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadNotifications();
    });
    const timer = window.setInterval(loadNotifications, 20000);
    return () => window.clearInterval(timer);
  }, [loadNotifications]);

  async function handleMarkRead(id: string) {
    try {
      await markNotificationReadApi(id);
      setItems((prev) =>
        prev.map((item) =>
          item.id === id ? { ...item, is_read: true } : item,
        ),
      );
      setUnreadCount((prev) => Math.max(0, prev - 1));
    } catch {
      return;
    }
  }

  async function handleMarkAllRead() {
    if (unreadCount === 0 || markingAll) return;
    setMarkingAll(true);
    try {
      await markAllNotificationsReadApi();
      setItems((prev) => prev.map((item) => ({ ...item, is_read: true })));
      setUnreadCount(0);
    } catch {
      return;
    } finally {
      setMarkingAll(false);
    }
  }

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next) void loadNotifications();
        }}
        aria-label={t("notificationsTitle")}
        className="lg-chip relative flex h-10 w-10 items-center justify-center rounded-xl text-[var(--text-secondary)] transition hover:text-[var(--text-primary)]"
      >
        <Bell className="h-4 w-4" />
        {unreadCount > 0 ? (
          <span className="tabular-nums absolute -top-1 -end-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--ubma-crimson-strong)] px-1 font-mono text-[10px] font-bold text-white">
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        ) : null}
      </button>

      {open ? (
        <div
          className="lg-menu absolute end-0 top-12 z-40 w-80 max-w-[calc(100vw-2rem)] rounded-2xl p-3"
          role="region"
          aria-label={t("notificationsTitle")}
        >
          <div className="flex items-center justify-between gap-2 border-b border-[var(--glass-border-subtle)] px-2 pb-2">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-[var(--text-primary)]">
                {t("notificationsTitle")}
              </span>
              <span className="tabular-nums font-mono text-[11px] text-[var(--text-muted)]">
                {unreadCount}
              </span>
            </div>
            {unreadCount > 0 ? (
              <button
                type="button"
                disabled={markingAll}
                onClick={() => void handleMarkAllRead()}
                className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-semibold text-[var(--ubma-emerald)] transition hover:bg-[var(--ubma-emerald-soft)] disabled:opacity-50"
              >
                <CheckCheck className="h-3.5 w-3.5" />
                <span>{t("markAllAsRead")}</span>
              </button>
            ) : null}
          </div>

          <div className="mt-2 max-h-72 space-y-1.5 overflow-y-auto">
            {items.length === 0 ? (
              <p className="px-2 py-4 text-center text-xs text-[var(--text-muted)]">
                {t("notificationsEmpty")}
              </p>
            ) : (
              items.slice(0, 12).map((item) => {
                const targetUrl =
                  item.target_url ||
                  (typeof item.metadata?.target_url === "string"
                    ? item.metadata.target_url
                    : null);
                return (
                  <div
                    key={item.id}
                    onClick={() => {
                      if (!item.is_read) void handleMarkRead(item.id);
                      if (targetUrl) {
                        setOpen(false);
                        router.push(targetUrl);
                      }
                    }}
                    className={`rounded-xl px-3 py-2 text-start transition ${
                      targetUrl ? "cursor-pointer hover:ring-1 hover:ring-[var(--ubma-emerald)]" : ""
                    } ${
                      item.is_read
                        ? "opacity-70"
                        : "border border-[var(--glass-border-subtle)] bg-[var(--ubma-emerald-soft)]"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-xs font-semibold text-[var(--text-primary)]">
                        {item.title}
                      </p>
                      {!item.is_read ? (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleMarkRead(item.id);
                          }}
                          title={t("markAsRead")}
                          className="shrink-0 text-[var(--ubma-emerald)] hover:opacity-80"
                        >
                          <CheckCheck className="h-3.5 w-3.5" />
                        </button>
                      ) : null}
                    </div>
                    <p className="mt-0.5 text-[11px] leading-relaxed text-[var(--text-secondary)]">
                      {item.body}
                    </p>
                  </div>
                );
              })
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
