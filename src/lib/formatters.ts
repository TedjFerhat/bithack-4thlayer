import type {
  MaintenanceStatus,
  MaintenanceUrgency,
  ReservationStatus,
  ReservationUsageType,
  RoomSpaceType,
  RoomStatus,
} from "@/lib/api";
import type { Locale } from "@/lib/i18n";

const SPACE_TYPE_LABELS: Record<Locale, Record<RoomSpaceType, string>> = {
  fr: {
    amphitheatre: "Amphithéâtre",
    td: "Salle TD",
    tp: "Salle TP",
    labo_pedagogique: "Labo pédagogique",
    reunion: "Salle réunion",
    visioconference: "Visioconférence",
    espace_sportif: "Espace sportif",
  },
  ar: {
    amphitheatre: "مدرج",
    td: "قاعة أعمال موجهة",
    tp: "قاعة أعمال تطبيقية",
    labo_pedagogique: "مخبر بيداغوجي",
    reunion: "قاعة اجتماعات",
    visioconference: "قاعة تحاضر عن بعد",
    espace_sportif: "فضاء رياضي",
  },
  en: {
    amphitheatre: "Amphitheatre",
    td: "Tutorial Room",
    tp: "Lab / Practical",
    labo_pedagogique: "Teaching Lab",
    reunion: "Meeting Room",
    visioconference: "Video Conference",
    espace_sportif: "Sports Facility",
  },
};

const USAGE_LABELS: Record<Locale, Record<ReservationUsageType, string>> = {
  fr: {
    cours_regulier: "Cours régulier",
    examen: "Examen",
    evenement: "Événement",
    reunion: "Réunion",
    usage_libre: "Usage libre",
    manifestation: "Manifestation",
    soutenance: "Soutenance",
  },
  ar: {
    cours_regulier: "درس منتظم",
    examen: "امتحان",
    evenement: "تظاهرة",
    reunion: "اجتماع",
    usage_libre: "استخدام حر",
    manifestation: "تظاهرة كبرى",
    soutenance: "مناقشة",
  },
  en: {
    cours_regulier: "Regular Class",
    examen: "Exam",
    evenement: "Event",
    reunion: "Meeting",
    usage_libre: "Open Study",
    manifestation: "Manifestation",
    soutenance: "Thesis Defense",
  },
};

const RES_STATUS_LABELS: Record<Locale, Record<ReservationStatus, string>> = {
  fr: {
    demandee: "Demandée",
    en_arbitrage: "En arbitrage",
    confirmee: "Confirmée",
    refusee: "Refusée",
    annulee: "Annulée",
    terminee: "Terminée",
  },
  ar: {
    demandee: "قيد الطلب",
    en_arbitrage: "قيد التحكيم",
    confirmee: "مؤكدة",
    refusee: "مرفوضة",
    annulee: "ملغاة",
    terminee: "منتهية",
  },
  en: {
    demandee: "Requested",
    en_arbitrage: "In Arbitrage",
    confirmee: "Confirmed",
    refusee: "Refused",
    annulee: "Cancelled",
    terminee: "Completed",
  },
};

const MAINT_STATUS_LABELS: Record<Locale, Record<MaintenanceStatus, string>> = {
  fr: {
    declare: "Déclaré",
    planifie: "Planifié",
    en_cours: "En cours",
    resolu: "Résolu",
    cloture: "Clôturé",
  },
  ar: {
    declare: "مصرّح به",
    planifie: "مخطط",
    en_cours: "قيد الإنجاز",
    resolu: "تم الإصلاح",
    cloture: "مغلق",
  },
  en: {
    declare: "Reported",
    planifie: "Planned",
    en_cours: "In Progress",
    resolu: "Resolved",
    cloture: "Closed",
  },
};

const URGENCY_LABELS: Record<Locale, Record<MaintenanceUrgency, string>> = {
  fr: {
    basse: "Basse",
    moyenne: "Moyenne",
    haute: "Haute",
    critique: "Critique",
  },
  ar: {
    basse: "منخفضة",
    moyenne: "متوسطة",
    haute: "عالية",
    critique: "حرجة",
  },
  en: {
    basse: "Low",
    moyenne: "Medium",
    haute: "High",
    critique: "Critical",
  },
};

export function formatSpaceType(value: RoomSpaceType, locale: Locale): string {
  return SPACE_TYPE_LABELS[locale][value] ?? value;
}

export function formatUsageType(
  value: ReservationUsageType,
  locale: Locale,
): string {
  return USAGE_LABELS[locale][value] ?? value;
}

export function formatReservationStatus(
  value: ReservationStatus,
  locale: Locale,
): string {
  return RES_STATUS_LABELS[locale][value] ?? value;
}

export function formatMaintenanceStatus(
  value: MaintenanceStatus,
  locale: Locale,
): string {
  return MAINT_STATUS_LABELS[locale][value] ?? value;
}

export function formatUrgency(
  value: MaintenanceUrgency,
  locale: Locale,
): string {
  return URGENCY_LABELS[locale][value] ?? value;
}

export function formatRoomStatus(value: RoomStatus, locale: Locale): string {
  if (value === "maintenance") {
    return locale === "ar"
      ? "صيانة"
      : locale === "en"
        ? "Maintenance"
        : "Maintenance";
  }
  return locale === "ar"
    ? "متاحة"
    : locale === "en"
      ? "Available"
      : "Disponible";
}

export function formatTriggerType(
  value: "priority_override" | "maintenance_block",
  locale: Locale,
): string {
  if (value === "maintenance_block") {
    return locale === "ar"
      ? "توقف للصيانة"
      : locale === "en"
        ? "Maintenance Block"
        : "Blocage maintenance";
  }
  return locale === "ar"
    ? "أولوية حجز"
    : locale === "en"
      ? "Priority Override"
      : "Priorité académique";
}

export function formatAlgiersClock(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) {
    const m = iso.match(/T(\d{2}:\d{2})/);
    return m ? m[1] : "";
  }
  return new Intl.DateTimeFormat("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Africa/Algiers",
  }).format(d);
}

export function formatAlgiersDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10);
  const parts = new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    timeZone: "Africa/Algiers",
  }).formatToParts(d);
  const y = parts.find((p) => p.type === "year")?.value ?? "";
  const m = parts.find((p) => p.type === "month")?.value ?? "";
  const day = parts.find((p) => p.type === "day")?.value ?? "";
  return `${y}-${m}-${day}`;
}

export function formatAlgiersDateTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 16).replace("T", " ");
  return new Intl.DateTimeFormat("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Africa/Algiers",
  }).format(d);
}

export function formatAlgiersSlot(startIso: string, endIso: string): string {
  const s = new Date(startIso);
  const e = new Date(endIso);
  if (Number.isNaN(s.getTime()) || Number.isNaN(e.getTime())) {
    return `${startIso.slice(0, 16).replace("T", " ")} → ${endIso.slice(11, 16)}`;
  }
  const day = new Intl.DateTimeFormat("fr-FR", {
    weekday: "short",
    day: "2-digit",
    month: "short",
    timeZone: "Africa/Algiers",
  })
    .format(s)
    .replace(".", "");
  return `${day.charAt(0).toUpperCase() + day.slice(1)} • ${formatAlgiersClock(startIso)}–${formatAlgiersClock(endIso)}`;
}
