"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  CalendarCheck2,
  CalendarDays,
  GitCompareArrows,
  LogOut,
  MapPin,
  Menu,
  Moon,
  Network,
  Search,
  Smartphone,
  Sun,
  Wrench,
  X,
} from "lucide-react";
import { CopilotModal } from "@/components/copilot/copilot-modal";
import { NotificationsBell } from "@/components/shell/notifications-bell";
import {
  useWorkspace,
  WorkspaceProvider,
} from "@/components/shell/workspace-context";
import { useAuth } from "@/lib/auth";
import { type UserRole } from "@/lib/api";
import { useI18n, type Locale } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";

interface NavItem {
  href: string;
  labelKey:
    | "navMap"
    | "navReservations"
    | "navCalendar"
    | "navMaintenance"
    | "navArbitrage"
    | "navInterop"
    | "navReports"
    | "navCampus";
  icon: typeof MapPin;
  allowedRoles?: UserRole[];
}

const NAV_ITEMS: NavItem[] = [
  { href: "/map", labelKey: "navMap", icon: MapPin },
  { href: "/reservations", labelKey: "navReservations", icon: CalendarCheck2 },
  { href: "/calendar", labelKey: "navCalendar", icon: CalendarDays },
  { href: "/maintenance", labelKey: "navMaintenance", icon: Wrench },
  {
    href: "/arbitrage",
    labelKey: "navArbitrage",
    icon: GitCompareArrows,
    allowedRoles: ["A3", "N1", "N2", "N3", "ADMIN"],
  },
  {
    href: "/interop",
    labelKey: "navInterop",
    icon: Network,
    allowedRoles: ["A3", "N1", "N2", "N3", "ADMIN"],
  },
  {
    href: "/reports",
    labelKey: "navReports",
    icon: BarChart3,
    allowedRoles: ["N1", "N2", "N3", "ADMIN"],
  },
  { href: "/campus", labelKey: "navCampus", icon: Smartphone },
];

function ShellInner({
  children,
  copilotOpen,
  setCopilotOpen,
}: {
  children: ReactNode;
  copilotOpen: boolean;
  setCopilotOpen: (open: boolean) => void;
}) {
  const { user, logout, hasAnyRole } = useAuth();
  const { t, locale, setLocale } = useI18n();
  const { theme, toggleTheme } = useTheme();
  const { openBookingDrawer } = useWorkspace();
  const pathname = usePathname();
  const router = useRouter();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const visibleNav = NAV_ITEMS.filter(
    (item) => !item.allowedRoles || hasAnyRole(item.allowedRoles),
  );

  function handleLogout() {
    logout();
    router.replace("/login");
  }

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <aside className="lg-panel hidden w-64 shrink-0 flex-col justify-between border-e border-[var(--glass-border-subtle)] p-4 lg:flex">
        <div className="space-y-6">
          <div className="flex items-center gap-2.5 px-2">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]">
              <MapPin className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-[var(--text-primary)]">
                {t("brandTitle")}
              </p>
              <p className="truncate text-[11px] text-[var(--text-muted)]">
                {t("brandSubtitle")}
              </p>
            </div>
          </div>

          <nav className="space-y-1">
            {visibleNav.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex min-h-[42px] items-center gap-3 rounded-xl px-3 text-sm font-medium transition ${
                    active
                      ? "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                      : "text-[var(--text-secondary)] hover:bg-[var(--glass-chip-fill)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="truncate">{t(item.labelKey)}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="space-y-3 border-t border-[var(--glass-border-subtle)] pt-4">
          <div className="flex items-center justify-between px-2">
            <span className="font-mono text-xs font-bold text-[var(--ubma-emerald)]">
              {user?.role ?? "—"}
            </span>
            <span className="truncate text-[11px] text-[var(--text-muted)]">
              {user?.email ?? ""}
            </span>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="lg-chip flex min-h-[40px] w-full items-center justify-center gap-2 rounded-xl text-xs font-medium text-[var(--text-secondary)] transition hover:border-[var(--ubma-crimson)] hover:text-[var(--ubma-crimson)]"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>{t("logout")}</span>
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="lg-panel sticky top-0 z-30 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--glass-border-subtle)] px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Menu"
              className="lg-chip flex h-10 w-10 items-center justify-center rounded-xl text-[var(--text-primary)] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={() => setCopilotOpen(true)}
              className="lg-chip flex min-h-[40px] items-center gap-2.5 rounded-xl px-3 text-xs text-[var(--text-secondary)] transition hover:border-[var(--ubma-emerald)] hover:text-[var(--text-primary)]"
            >
              <Search className="h-3.5 w-3.5 text-[var(--ubma-emerald)]" />
              <span className="hidden sm:inline">{t("searchOrBookCmdK")}</span>
              <kbd className="rounded border border-[var(--glass-border-subtle)] px-1.5 py-0.5 font-mono text-[10px]">
                ⌘K
              </kbd>
            </button>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2">
            <span className="lg-chip hidden rounded-lg px-2.5 py-1.5 font-mono text-xs font-semibold text-[var(--ubma-emerald)] sm:inline-flex">
              {user?.role}
            </span>

            <NotificationsBell />

            <div className="flex items-center gap-1">
              {(["fr", "ar", "en"] as Locale[]).map((code) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => setLocale(code)}
                  className={`lg-chip min-h-[36px] rounded-lg px-2 font-mono text-[11px] font-semibold uppercase ${
                    locale === code
                      ? "border-[var(--ubma-emerald)] text-[var(--ubma-emerald)]"
                      : "text-[var(--text-secondary)]"
                  }`}
                >
                  {code}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Theme"
              className="lg-chip flex h-10 w-10 items-center justify-center rounded-xl text-[var(--text-secondary)]"
            >
              {theme === "dark" ? (
                <Sun className="h-4 w-4" />
              ) : (
                <Moon className="h-4 w-4" />
              )}
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          {children}
        </main>
      </div>

      {mobileNavOpen ? (
        <div className="fixed inset-0 z-50 flex bg-black/70 backdrop-blur-sm lg:hidden">
          <div className="lg-modal flex h-full w-72 flex-col justify-between p-4">
            <div className="space-y-5">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-[var(--text-primary)]">
                  {t("brandTitle")}
                </span>
                <button
                  type="button"
                  onClick={() => setMobileNavOpen(false)}
                  className="flex h-9 w-9 items-center justify-center rounded-lg text-[var(--text-muted)]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <nav className="space-y-1">
                {visibleNav.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileNavOpen(false)}
                      className={`flex min-h-[44px] items-center gap-3 rounded-xl px-3 text-sm font-medium ${
                        active
                          ? "bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                          : "text-[var(--text-secondary)]"
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                      <span>{t(item.labelKey)}</span>
                    </Link>
                  );
                })}
              </nav>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              className="lg-chip flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl text-xs font-medium text-[var(--ubma-crimson)]"
            >
              <LogOut className="h-4 w-4" />
              <span>{t("logout")}</span>
            </button>
          </div>
        </div>
      ) : null}

      <CopilotModal
        open={copilotOpen}
        onClose={() => setCopilotOpen(false)}
        onSelectRoom={(room, suggested) => {
          openBookingDrawer({
            roomId: room.id,
            roomCode: room.code,
            roomName: room.name,
            maxCapacity: room.max_capacity,
            startTime: suggested?.start_time,
            endTime: suggested?.end_time,
            headcount: suggested?.headcount,
            usageType: suggested?.usage_type,
            requiredEquipment: suggested?.required_equipment ?? room.equipment,
          });
        }}
      />
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth();
  const router = useRouter();
  const [copilotOpen, setCopilotOpen] = useState(false);

  useEffect(() => {
    if (ready && !user) {
      router.replace("/login");
    }
  }, [ready, user, router]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCopilotOpen((prev) => !prev);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const sessionResolved = ready && Boolean(user);

  return (
    <WorkspaceProvider onOpenCopilot={() => setCopilotOpen(true)}>
      {sessionResolved ? null : (
        <div
          className="fixed inset-0 z-[60] flex items-center justify-center bg-[var(--bg-canvas)] p-6"
          role="status"
          aria-live="polite"
        >
          <div className="lg-panel rounded-2xl px-6 py-4 text-xs text-[var(--text-secondary)]">
            UBMA · R13
          </div>
        </div>
      )}
      <div
        aria-hidden={!sessionResolved}
        inert={!sessionResolved}
        className="contents"
      >
        <ShellInner copilotOpen={copilotOpen} setCopilotOpen={setCopilotOpen}>
          {children}
        </ShellInner>
      </div>
    </WorkspaceProvider>
  );
}
