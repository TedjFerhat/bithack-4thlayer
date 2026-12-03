"use client";

import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import {
  Activity,
  CheckCircle2,
  Database,
  Globe,
  Mail,
  Moon,
  RefreshCw,
  Server,
  ShieldCheck,
  Sun,
  XCircle,
} from "lucide-react";
import {
  DEFAULT_LOCALE,
  getDictionary,
  getDirection,
  normalizeLocale,
  SUPPORTED_LOCALES,
  type Locale,
} from "@/lib/i18n";

interface HealthResponse {
  status: "ok" | "degraded";
  timestamp: string;
  totalLatencyMs: number;
  services: {
    postgres: {
      connected: boolean;
      latencyMs: number;
      extensions: {
        btree_gist: boolean;
        pgcrypto: boolean;
      };
      error: string | null;
    };
    redis: {
      connected: boolean;
      latencyMs: number;
      error: string | null;
    };
  };
}

type ThemeMode = "dark" | "light";

const PREFS_EVENT = "r13-prefs-change";

function subscribePrefs(callback: () => void): () => void {
  window.addEventListener("storage", callback);
  window.addEventListener(PREFS_EVENT, callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener(PREFS_EVENT, callback);
  };
}

function getLocaleSnapshot(): Locale {
  return normalizeLocale(window.localStorage.getItem("r13-locale"));
}

function getThemeSnapshot(): ThemeMode {
  return window.localStorage.getItem("r13-theme") === "light"
    ? "light"
    : "dark";
}

export function HealthShell() {
  const locale = useSyncExternalStore<Locale>(
    subscribePrefs,
    getLocaleSnapshot,
    () => DEFAULT_LOCALE
  );
  const theme = useSyncExternalStore<ThemeMode>(
    subscribePrefs,
    getThemeSnapshot,
    () => "dark"
  );
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const dict = getDictionary(locale);

  const applyLocale = useCallback((nextLocale: Locale) => {
    window.localStorage.setItem("r13-locale", nextLocale);
    window.dispatchEvent(new Event(PREFS_EVENT));
  }, []);

  const applyTheme = useCallback((nextTheme: ThemeMode) => {
    window.localStorage.setItem("r13-theme", nextTheme);
    window.dispatchEvent(new Event(PREFS_EVENT));
  }, []);

  const fetchHealth = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetch("/api/health", { cache: "no-store" });
      const data = (await response.json()) as HealthResponse;
      setHealth(data);
    } catch {
      setHealth(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = getDirection(locale);
  }, [locale]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    let active = true;
    fetch("/api/health", { cache: "no-store" })
      .then((res) => res.json() as Promise<HealthResponse>)
      .then((data) => {
        if (active) {
          setHealth(data);
          setLoading(false);
        }
      })
      .catch(() => {
        if (active) {
          setHealth(null);
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const isHealthy = health?.status === "ok";

  return (
    <main className="min-h-screen w-full px-4 py-6 sm:px-6 sm:py-10">
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-6">
        <header className="glass-surface flex flex-wrap items-center justify-between gap-3 rounded-2xl px-4 py-3 sm:px-5">
          <div className="flex items-center gap-2.5">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border-specular)] bg-[var(--bg-elevated)] font-mono text-xs font-semibold text-[var(--accent-primary)]">
              R13
            </span>
            <div className="flex flex-col">
              <span className="text-xs font-medium text-[var(--text-secondary)]">
                {dict.institution}
              </span>
              <span className="text-xs text-[var(--text-muted)]">
                {dict.moduleCode}
              </span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div
              className="glass-pill inline-flex items-center rounded-xl p-1"
              role="group"
              aria-label="Language"
            >
              <Globe className="ms-1.5 me-1 h-3.5 w-3.5 text-[var(--text-muted)]" />
              {SUPPORTED_LOCALES.map((loc) => {
                const active = locale === loc;
                return (
                  <button
                    key={loc}
                    type="button"
                    onClick={() => applyLocale(loc)}
                    className={`rounded-lg px-2.5 py-1 text-xs font-semibold uppercase transition-colors ${
                      active
                        ? "bg-[var(--accent-primary)] text-[var(--accent-primary-fg)]"
                        : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {loc}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={() => applyTheme(theme === "dark" ? "light" : "dark")}
              className="glass-pill inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition-colors hover:border-[var(--border-specular)]"
              aria-label={theme === "dark" ? dict.themeLight : dict.themeDark}
            >
              {theme === "dark" ? (
                <Sun className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
              ) : (
                <Moon className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
              )}
              <span>{theme === "dark" ? dict.themeLight : dict.themeDark}</span>
            </button>
          </div>
        </header>

        <section className="glass-elevated flex flex-col gap-4 rounded-2xl p-5 sm:p-7">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex max-w-2xl flex-col gap-2">
              <div className="inline-flex w-fit items-center gap-2 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-elevated)] px-3 py-1 text-xs font-medium">
                {loading ? (
                  <>
                    <Activity className="h-3.5 w-3.5 animate-pulse text-[var(--accent-primary)]" />
                    <span className="text-[var(--text-secondary)]">
                      {dict.statusChecking}
                    </span>
                  </>
                ) : isHealthy ? (
                  <>
                    <CheckCircle2 className="h-3.5 w-3.5 text-[var(--status-ok)]" />
                    <span className="text-[var(--status-ok)]">
                      {dict.statusOperational}
                    </span>
                  </>
                ) : (
                  <>
                    <XCircle className="h-3.5 w-3.5 text-[var(--status-error)]" />
                    <span className="text-[var(--status-error)]">
                      {dict.statusDegraded}
                    </span>
                  </>
                )}
              </div>

              <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)] sm:text-3xl">
                {dict.title}
              </h1>
              <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                {dict.subtitle}
              </p>
            </div>

            <button
              type="button"
              onClick={() => void fetchHealth()}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-xl bg-[var(--accent-primary)] px-4 py-2 text-xs font-semibold text-[var(--accent-primary-fg)] transition-opacity hover:opacity-90 disabled:opacity-60"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
              />
              <span>{dict.refreshHealth}</span>
            </button>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <StatusTile
              icon={<Database className="h-4 w-4 text-[var(--accent-primary)]" />}
              label={dict.postgresLabel}
              ok={Boolean(health?.services.postgres.connected)}
              statusText={
                health?.services.postgres.connected
                  ? dict.connected
                  : dict.unreachable
              }
              meta={
                health?.services.postgres.connected
                  ? `${health.services.postgres.latencyMs} ${dict.latencyUnit}`
                  : health?.services.postgres.error ?? "—"
              }
            />

            <StatusTile
              icon={<Server className="h-4 w-4 text-[var(--accent-primary)]" />}
              label={dict.redisLabel}
              ok={Boolean(health?.services.redis.connected)}
              statusText={
                health?.services.redis.connected
                  ? dict.connected
                  : dict.unreachable
              }
              meta={
                health?.services.redis.connected
                  ? `${health.services.redis.latencyMs} ${dict.latencyUnit}`
                  : health?.services.redis.error ?? "—"
              }
            />

            <StatusTile
              icon={<ShieldCheck className="h-4 w-4 text-[var(--accent-primary)]" />}
              label={dict.btreeGistLabel}
              ok={Boolean(health?.services.postgres.extensions.btree_gist)}
              statusText={
                health?.services.postgres.extensions.btree_gist
                  ? dict.enabled
                  : dict.missing
              }
              meta="EXCLUDE USING gist (room_id WITH =, time_slot WITH &&)"
            />

            <StatusTile
              icon={<ShieldCheck className="h-4 w-4 text-[var(--accent-primary)]" />}
              label={dict.pgcryptoLabel}
              ok={Boolean(health?.services.postgres.extensions.pgcrypto)}
              statusText={
                health?.services.postgres.extensions.pgcrypto
                  ? dict.enabled
                  : dict.missing
              }
              meta="UUID / SHA-256"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-hairline)] pt-4 text-xs text-[var(--text-muted)]">
            <div className="flex items-center gap-2">
              <Mail className="h-3.5 w-3.5" />
              <span>{dict.mailpitLabel}: 127.0.0.1:8025</span>
            </div>
            <div className="tabular-metrics font-mono">
              {dict.endpointLabel}: GET /api/health
              {health ? ` · ${health.totalLatencyMs} ${dict.latencyUnit}` : ""}
            </div>
          </div>
        </section>

        <footer className="px-1 text-center text-xs text-[var(--text-muted)]">
          {dict.architectureNote}
        </footer>
      </div>
    </main>
  );
}

interface StatusTileProps {
  icon: React.ReactNode;
  label: string;
  ok: boolean;
  statusText: string;
  meta: string;
}

function StatusTile({ icon, label, ok, statusText, meta }: StatusTileProps) {
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-elevated)] p-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {icon}
          <span className="text-sm font-medium text-[var(--text-primary)]">
            {label}
          </span>
        </div>
        <span
          className="rounded-full px-2.5 py-0.5 text-xs font-semibold"
          style={{
            color: ok ? "var(--status-ok)" : "var(--status-error)",
            backgroundColor: ok ? "var(--status-ok-bg)" : "var(--status-error-bg)",
          }}
        >
          {statusText}
        </span>
      </div>
      <div className="tabular-metrics truncate font-mono text-xs text-[var(--text-muted)]">
        {meta}
      </div>
    </div>
  );
}
