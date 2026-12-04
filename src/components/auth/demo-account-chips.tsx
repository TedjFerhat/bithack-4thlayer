"use client";

import type { UserRole } from "@/lib/api";

interface DemoAccountOption {
  role: UserRole;
  email: string;
  scope: string;
  mfa: boolean;
}

const DEMO_ACCOUNTS: DemoAccountOption[] = [
  { role: "ADMIN", email: "admin@univ-annaba.dz", scope: "Superuser", mfa: true },
  { role: "A1", email: "a1@univ-annaba.dz", scope: "Étudiant", mfa: false },
  { role: "A2", email: "a2@univ-annaba.dz", scope: "Enseignant", mfa: false },
  { role: "A3", email: "a3@univ-annaba.dz", scope: "ATS / MGx", mfa: true },
  { role: "N1", email: "n1@univ-annaba.dz", scope: "Département", mfa: true },
  { role: "N2", email: "n2@univ-annaba.dz", scope: "Faculté", mfa: true },
  { role: "N3", email: "n3@univ-annaba.dz", scope: "Rectorat", mfa: true },
  { role: "N4", email: "n4@univ-annaba.dz", scope: "Laboratoire", mfa: false },
];

interface DemoAccountChipsProps {
  title: string;
  onSelect: (email: string, password: string) => void;
}

export function DemoAccountChips({ title, onSelect }: DemoAccountChipsProps) {
  return (
    <div className="space-y-2.5">
      <p className="text-xs font-medium tracking-wide text-[var(--text-muted)] uppercase">
        {title}
      </p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {DEMO_ACCOUNTS.map((acc) => (
          <button
            key={acc.role}
            type="button"
            onClick={() => onSelect(acc.email, "12345678")}
            className="lg-chip flex min-h-[44px] flex-col items-start justify-center rounded-xl px-3 py-2 text-start transition hover:border-[var(--ubma-emerald)] focus-visible:outline-2 focus-visible:outline-[var(--ubma-emerald)]"
          >
            <div className="flex w-full items-center justify-between gap-1">
              <span className="font-mono text-xs font-semibold text-[var(--text-primary)]">
                {acc.role}
              </span>
              {acc.mfa ? (
                <span className="rounded bg-[var(--ubma-gold-soft)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--ubma-gold)]">
                  MFA
                </span>
              ) : null}
            </div>
            <span className="truncate text-[11px] text-[var(--text-muted)]">
              {acc.scope}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
