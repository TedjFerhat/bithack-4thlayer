"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  Boxes,
  CalendarCheck2,
  CalendarDays,
  GitCompareArrows,
  Layers,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Network,
  QrCode,
  Smartphone,
  Sparkles,
  Wrench,
  X,
} from "lucide-react";
import { CopilotModal } from "@/components/copilot/copilot-modal";
import { QrCodeModal } from "@/components/qr/qr-code-modal";
import { NotificationsBell } from "@/components/shell/notifications-bell";
import {
  useWorkspace,
  WorkspaceProvider,
} from "@/components/shell/workspace-context";
import { type UserProfile, type UserRole } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n, type Locale } from "@/lib/i18n";

interface NavItem {
  href: string;
  labelKey:
    | "navDashboard"
    | "navMap"
    | "navAttribution"
    | "navReservations"
    | "navCalendar"
    | "navMaintenance"
    | "navInventory"
    | "navArbitrage"
    | "navInterop"
    | "navReports"
    | "navCampus";
  icon: typeof MapPin;
  allowedRoles?: UserRole[];
}

const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", labelKey: "navDashboard", icon: LayoutDashboard },
  { href: "/map", labelKey: "navMap", icon: MapPin },
  { href: "/attribution", labelKey: "navAttribution", icon: Layers },
  { href: "/reservations", labelKey: "navReservations", icon: CalendarCheck2 },
  { href: "/calendar", labelKey: "navCalendar", icon: CalendarDays },
  { href: "/maintenance", labelKey: "navMaintenance", icon: Wrench },
  { href: "/inventory", labelKey: "navInventory", icon: Boxes },
  { href: "/arbitrage", labelKey: "navArbitrage", icon: GitCompareArrows },
  { href: "/interop", labelKey: "navInterop", icon: Network },
  { href: "/reports", labelKey: "navReports", icon: BarChart3 },
  { href: "/campus", labelKey: "navCampus", icon: Smartphone },
];

function canAccessNav(href: string, user: UserProfile | null): boolean {
  if (!user) return false;
  const role: UserRole = user.role;
  const sub = user.sub_role;
  if (role === "ADMIN") return true;
  if (href === "/campus") return true;
  if (role === "A1") {
    return href === "/map" || href === "/calendar" || href === "/maintenance";
  }
  if (role === "A2" || role === "N4") {
    return (
      href === "/map" ||
      href === "/reservations" ||
      href === "/calendar" ||
      href === "/maintenance"
    );
  }
  if (role === "A3") {
    if (sub === "responsable_maintenance") {
      return (
        href === "/dashboard" ||
        href === "/maintenance" ||
        href === "/calendar" ||
        href === "/map"
      );
    }
    if (sub === "agent_maintenance") {
      return href === "/maintenance" || href === "/calendar" || href === "/map";
    }
    return (
      href === "/map" ||
      href === "/attribution" ||
      href === "/reservations" ||
      href === "/calendar" ||
      href === "/inventory" ||
      href === "/maintenance" ||
      href === "/interop"
    );
  }
  if (role === "N1") {
    return (
      href === "/dashboard" ||
      href === "/map" ||
      href === "/attribution" ||
      href === "/reservations" ||
      href === "/calendar" ||
      href === "/maintenance" ||
      href === "/inventory" ||
      href === "/interop" ||
      href === "/reports"
    );
  }
  if (role === "N2") {
    return (
      href === "/dashboard" ||
      href === "/map" ||
      href === "/attribution" ||
      href === "/reservations" ||
      href === "/calendar" ||
      href === "/arbitrage" ||
      href === "/maintenance" ||
      href === "/inventory" ||
      href === "/interop" ||
      href === "/reports"
    );
  }
  if (role === "N3") {
    return (
      href === "/dashboard" ||
      href === "/map" ||
      href === "/reservations" ||
      href === "/calendar" ||
      href === "/arbitrage" ||
      href === "/maintenance" ||
      href === "/inventory" ||
      href === "/interop" ||
      href === "/reports"
    );
  }
  return false;
}

function ShellInner({
  children,
  copilotOpen,
  setCopilotOpen,
}: {
  children: ReactNode;
  copilotOpen: boolean;
  setCopilotOpen: (open: boolean) => void;
}) {
  const { user, logout } = useAuth();
  const { t, locale, setLocale } = useI18n();
  const { openBookingDrawer } = useWorkspace();
  const pathname = usePathname();
  const router = useRouter();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [mobileQrOpen, setMobileQrOpen] = useState(false);

  const visibleNav = NAV_ITEMS.filter((item) => canAccessNav(item.href, user));

  function handleLogout() {
    logout();
    router.replace("/login");
  }

  const campusQrUrl =
    typeof window !== "undefined"
      ? `${window.location.origin}/campus`
      : "http://localhost:3000/campus";

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <aside className="lg-panel sticky top-0 hidden h-screen w-64 shrink-0 flex-col justify-between overflow-y-auto border-e border-[var(--glass-border-subtle)] p-4 lg:flex">
        <div className="space-y-6">
          <div className="flex items-center gap-3 px-2">
            <img
              src="/ubmasys-logo.png"
              alt="UBMAsys"
              className="h-9 w-auto shrink-0 object-contain"
            />
            <div className="min-w-0">
              <p className="font-display truncate text-base font-bold tracking-tight text-[var(--text-primary)]">
                {t("brandTitle")}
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
          <div className="flex min-w-0 flex-1 items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Menu"
              className="lg-chip flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-[var(--text-primary)] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={() => setCopilotOpen(true)}
              className="flex min-h-[42px] w-full max-w-md items-center justify-between gap-3 rounded-full border border-slate-200 bg-white px-4 text-left text-xs text-slate-500 shadow-sm transition hover:border-[var(--ubma-emerald)] hover:text-slate-800"
            >
              <span className="flex min-w-0 items-center gap-2.5">
                <Sparkles className="h-4 w-4 shrink-0 text-[var(--ubma-emerald)]" />
                <span className="truncate font-medium">
                  Rechercher une salle avec l&apos;IA (ex: 40 places, VP, MIAGE L2)...
                </span>
              </span>
              <kbd className="shrink-0 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-slate-600">
                ⌘K
              </kbd>
            </button>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2">
            <button
              type="button"
              onClick={() => setMobileQrOpen(true)}
              className="lg-chip inline-flex min-h-[36px] items-center gap-1.5 rounded-xl px-3 text-xs font-semibold text-[var(--ubma-blue)] transition hover:border-[var(--ubma-blue)]"
            >
              <QrCode className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">{t("qrMobileMapBtn")}</span>
            </button>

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
          </div>
        </header>

        <main
          className={
            pathname === "/map"
              ? "relative flex-1 overflow-hidden"
              : "mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6"
          }
        >
          {children}
        </main>
      </div>

      {mobileNavOpen ? (
        <div className="fixed inset-0 z-50 flex bg-slate-950/55 backdrop-blur-sm lg:hidden">
          <div className="lg-modal flex h-full w-72 flex-col justify-between p-4">
            <div className="space-y-5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <img
                    src="/ubmasys-logo.png"
                    alt="UBMAsys"
                    className="h-8 w-auto object-contain"
                  />
                  <span className="font-display text-sm font-bold text-[var(--text-primary)]">
                    {t("brandTitle")}
                  </span>
                </div>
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

      <QrCodeModal
        open={mobileQrOpen}
        title={t("navCampus")}
        codeLabel="CAMPUS-3D"
        subtitle={t("brandSubtitle")}
        qrValue={campusQrUrl}
        downloadLabel={t("qrDownloadPng")}
        printLabel={t("qrPrintPoster")}
        onClose={() => setMobileQrOpen(false)}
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
          <div className="lg-panel rounded-2xl px-6 py-4 font-display text-xs font-semibold text-[var(--text-secondary)]">
            UBMAsys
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
