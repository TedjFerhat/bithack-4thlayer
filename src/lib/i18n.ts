export type Locale = "fr" | "ar" | "en";

export const DEFAULT_LOCALE: Locale = "fr";

export const SUPPORTED_LOCALES: readonly Locale[] = ["fr", "ar", "en"] as const;

export interface AppDictionary {
  institution: string;
  moduleCode: string;
  title: string;
  subtitle: string;
  themeDark: string;
  themeLight: string;
  statusOperational: string;
  statusDegraded: string;
  statusChecking: string;
  refreshHealth: string;
  postgresLabel: string;
  btreeGistLabel: string;
  pgcryptoLabel: string;
  redisLabel: string;
  mailpitLabel: string;
  enabled: string;
  missing: string;
  connected: string;
  unreachable: string;
  latencyUnit: string;
  endpointLabel: string;
  architectureNote: string;
}

const DICTIONARIES: Record<Locale, AppDictionary> = {
  fr: {
    institution: "Université Badji Mokhtar Annaba · PUI-UBMA",
    moduleCode: "R13 · Patrimoine & Occupation des Salles",
    title: "Socle Infrastructure & Télémétrie Temps Réel",
    subtitle:
      "Validation de la connectivité PostgreSQL 16 (btree_gist), Redis 7 et du socle multilingue avant déploiement des modules M1–M5.",
    themeDark: "Obsidienne",
    themeLight: "Contraste élevé",
    statusOperational: "Système opérationnel",
    statusDegraded: "Dégradation détectée",
    statusChecking: "Vérification en cours…",
    refreshHealth: "Actualiser",
    postgresLabel: "PostgreSQL 16",
    btreeGistLabel: "Extension btree_gist",
    pgcryptoLabel: "Extension pgcrypto",
    redisLabel: "Redis 7 (Cache & SSE)",
    mailpitLabel: "Mailpit SMTP (RE-06)",
    enabled: "Activée",
    missing: "Absente",
    connected: "Connecté",
    unreachable: "Injoignable",
    latencyUnit: "ms",
    endpointLabel: "Point de contrôle",
    architectureNote:
      "Zéro double réservation garanti au niveau base de données · Bus temps réel Redis SSE · Conforme WCAG 2.1 AA",
  },
  ar: {
    institution: "جامعة باجي مختار عنابة · PUI-UBMA",
    moduleCode: "R13 · الممتلكات وشغل القاعات",
    title: "القاعدة التحتية ومراقبة الجاهزية الفورية",
    subtitle:
      "التحقق من اتصال PostgreSQL 16 (btree_gist) و Redis 7 والواجهة متعددة اللغات قبل تشغيل الوحدات M1–M5.",
    themeDark: "داكن أوبسيديان",
    themeLight: "تباين عالٍ",
    statusOperational: "النظام جاهز للعمل",
    statusDegraded: "تم رصد خلل",
    statusChecking: "جارٍ التحقق…",
    refreshHealth: "تحديث",
    postgresLabel: "PostgreSQL 16",
    btreeGistLabel: "امتداد btree_gist",
    pgcryptoLabel: "امتداد pgcrypto",
    redisLabel: "Redis 7 (الذاكرة و SSE)",
    mailpitLabel: "Mailpit SMTP (RE-06)",
    enabled: "مفعّل",
    missing: "غير موجود",
    connected: "متصل",
    unreachable: "غير متاح",
    latencyUnit: "مللي ثانية",
    endpointLabel: "نقطة الفحص",
    architectureNote:
      "منع الحجز المزدوج على مستوى قاعدة البيانات · بث فوري عبر Redis SSE · متوافق مع WCAG 2.1 AA",
  },
  en: {
    institution: "Badji Mokhtar Annaba University · PUI-UBMA",
    moduleCode: "R13 · Campus Spaces & Occupancy",
    title: "Infrastructure Foundation & Live Telemetry",
    subtitle:
      "Verifying PostgreSQL 16 (btree_gist), Redis 7, and multilingual RTL/LTR shell readiness prior to M1–M5 rollout.",
    themeDark: "Obsidian",
    themeLight: "High Contrast",
    statusOperational: "All systems operational",
    statusDegraded: "Degraded state detected",
    statusChecking: "Checking…",
    refreshHealth: "Refresh",
    postgresLabel: "PostgreSQL 16",
    btreeGistLabel: "btree_gist extension",
    pgcryptoLabel: "pgcrypto extension",
    redisLabel: "Redis 7 (Cache & SSE)",
    mailpitLabel: "Mailpit SMTP (RE-06)",
    enabled: "Enabled",
    missing: "Missing",
    connected: "Connected",
    unreachable: "Unreachable",
    latencyUnit: "ms",
    endpointLabel: "Health endpoint",
    architectureNote:
      "Database-enforced zero double bookings · Redis SSE real-time bus · WCAG 2.1 AA compliant",
  },
};

export function normalizeLocale(value: string | undefined | null): Locale {
  if (value === "ar" || value === "en" || value === "fr") {
    return value;
  }
  return DEFAULT_LOCALE;
}

export function getDirection(locale: Locale): "rtl" | "ltr" {
  return locale === "ar" ? "rtl" : "ltr";
}

export function getDictionary(locale: Locale): AppDictionary {
  return DICTIONARIES[locale];
}
