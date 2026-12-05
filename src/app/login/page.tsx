"use client";

import { useCallback, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Lock, Mail, ShieldCheck } from "lucide-react";
import { TotpMfaModal } from "@/components/auth/totp-mfa-modal";
import { TurnstileWidget } from "@/components/auth/turnstile-widget";
import { ApiError, loginApi, type AuthTokenResponse } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n, type Locale } from "@/lib/i18n";

const UBMA_DOMAIN_REGEX = /^[^\s@]+@univ-annaba\.dz$/i;

const DEMO_ACCOUNTS: Array<{
  email: string;
  roleLabel: string;
  desc: string;
  mfa: boolean;
}> = [
  { email: "a1@univ-annaba.dz", roleLabel: "A1", desc: "Étudiant", mfa: false },
  { email: "a2_1@univ-annaba.dz", roleLabel: "A2 #1", desc: "Enseignant", mfa: false },
  { email: "a2_2@univ-annaba.dz", roleLabel: "A2 #2", desc: "Enseignant", mfa: false },
  { email: "a3_salles@univ-annaba.dz", roleLabel: "A3 Salles", desc: "Salles & R7", mfa: false },
  { email: "a3_maint@univ-annaba.dz", roleLabel: "A3 Maint.", desc: "Resp. Maint.", mfa: false },
  { email: "a3_agent@univ-annaba.dz", roleLabel: "A3 Agent", desc: "Agent Maint.", mfa: false },
  { email: "n1_info@univ-annaba.dz", roleLabel: "N1 Info", desc: "Chef Dept. Info", mfa: false },
  { email: "n1_elec@univ-annaba.dz", roleLabel: "N1 Élec", desc: "Chef Dept. Élec", mfa: false },
  { email: "n2@univ-annaba.dz", roleLabel: "N2", desc: "Doyen Fac. Tech", mfa: false },
  { email: "n3@univ-annaba.dz", roleLabel: "N3", desc: "Rectorat MGx", mfa: false },
  { email: "n4@univ-annaba.dz", roleLabel: "N4", desc: "Directeur Labo", mfa: false },
  { email: "admin@univ-annaba.dz", roleLabel: "ADMIN", desc: "Superuser", mfa: true },
];

export default function LoginPage() {
  const { t, locale, setLocale } = useI18n();
  const { setSession } = useAuth();
  const router = useRouter();
  const submitBtnRef = useRef<HTMLButtonElement | null>(null);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [turnstileToken, setTurnstileToken] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [mfaChallenge, setMfaChallenge] = useState<{
    mfaToken: string;
    setupRequired: boolean;
    qrCode: string | null;
    otpauthUri: string | null;
    totpSecret: string | null;
  } | null>(null);

  const emailInvalid =
    email.trim().length > 0 && !UBMA_DOMAIN_REGEX.test(email.trim());

  const handleTurnstileVerify = useCallback((tok: string) => {
    setTurnstileToken(tok);
  }, []);

  const handleTurnstileExpire = useCallback(() => {
    setTurnstileToken("");
  }, []);

  function completeAuth(res: AuthTokenResponse) {
    if (res.access_token && res.user) {
      setSession({
        accessToken: res.access_token,
        refreshToken: res.refresh_token,
        user: res.user,
      });
      router.replace("/dashboard");
    }
  }

  function handleSelectDemo(demoEmail: string) {
    setEmail(demoEmail);
    setPassword("12345678");
    setErrorMsg(null);
    submitBtnRef.current?.focus();
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (mfaChallenge) return;
    const cleanedEmail = email.trim().toLowerCase();
    if (!UBMA_DOMAIN_REGEX.test(cleanedEmail)) {
      setErrorMsg(t("domainError"));
      return;
    }
    if (!turnstileToken) {
      setErrorMsg(t("turnstilePending"));
      return;
    }
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await loginApi({
        email: cleanedEmail,
        password,
        turnstile_token: turnstileToken,
      });
      if (res.mfa_required && res.mfa_token) {
        setMfaChallenge({
          mfaToken: res.mfa_token,
          setupRequired: res.mfa_setup_required,
          qrCode: res.qr_code ?? res.qr_png_base64 ?? null,
          otpauthUri: res.otpauth_uri ?? null,
          totpSecret: res.totp_secret ?? null,
        });
      } else {
        completeAuth(res);
      }
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Échec de connexion.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-[#F8FAFC] px-4 py-10">
      <div className="mb-4 flex w-full max-w-md items-center justify-end gap-1.5">
        {(["fr", "ar", "en"] as Locale[]).map((code) => (
          <button
            key={code}
            type="button"
            onClick={() => setLocale(code)}
            className={`lg-chip min-h-[34px] rounded-lg px-2.5 font-mono text-xs font-semibold uppercase transition ${
              locale === code
                ? "border-[var(--ubma-emerald)] bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]"
                : "text-[var(--text-secondary)]"
            }`}
          >
            {code}
          </button>
        ))}
      </div>

      <section className="w-full max-w-md rounded-3xl border border-slate-200/90 bg-white p-7 shadow-[0_18px_48px_-16px_rgba(15,23,42,0.12)] sm:p-8">
        <div className="flex flex-col items-center text-center">
          <img
            src="/ubmasys-logo.png"
            alt="UBMAsys"
            className="h-14 w-auto object-contain"
          />
          <p className="mt-3 font-display text-lg font-bold tracking-tight text-[var(--text-primary)]">
            {t("brandTitle")}
          </p>
        </div>

        <div className="mt-6 border-t border-slate-100 pt-6">
          <h1 className="font-display text-base font-semibold tracking-tight text-[var(--text-primary)]">
            {t("loginTitle")}
          </h1>
          <p className="mt-1 text-xs text-[var(--text-secondary)]">
            {t("loginSubtitle")}
          </p>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div className="space-y-1.5">
            <label
              htmlFor="login-email"
              className="block text-xs font-medium text-[var(--text-secondary)]"
            >
              {t("emailLabel")}
            </label>
            <div className="relative">
              <Mail className="pointer-events-none absolute top-1/2 start-3.5 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]" />
              <input
                id="login-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="role@univ-annaba.dz"
                className="min-h-[44px] w-full rounded-xl border border-slate-200 bg-white ps-10 pe-3.5 text-sm text-[var(--text-primary)] outline-none transition focus:border-[#0E8A4E] focus:ring-2 focus:ring-[#0E8A4E]/15"
              />
            </div>
            {emailInvalid ? (
              <p className="text-xs font-medium text-[var(--ubma-crimson)]">
                {t("domainError")}
              </p>
            ) : null}
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="login-password"
              className="block text-xs font-medium text-[var(--text-secondary)]"
            >
              {t("passwordLabel")}
            </label>
            <div className="relative">
              <Lock className="pointer-events-none absolute top-1/2 start-3.5 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]" />
              <input
                id="login-password"
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="min-h-[44px] w-full rounded-xl border border-slate-200 bg-white ps-10 pe-3.5 text-sm text-[var(--text-primary)] outline-none transition focus:border-[#0E8A4E] focus:ring-2 focus:ring-[#0E8A4E]/15"
              />
            </div>
          </div>

          <TurnstileWidget
            theme="light"
            onVerify={handleTurnstileVerify}
            onExpire={handleTurnstileExpire}
          />

          {errorMsg ? (
            <div
              role="alert"
              className="rounded-xl bg-[var(--ubma-crimson-soft)] px-3.5 py-2.5 text-xs font-medium text-[var(--ubma-crimson)]"
            >
              {errorMsg}
            </div>
          ) : null}

          <button
            ref={submitBtnRef}
            type="submit"
            disabled={loading}
            className="min-h-[46px] w-full rounded-xl bg-[#0E8A4E] px-4 text-sm font-semibold text-white shadow-sm transition hover:bg-[#0B7441] disabled:opacity-50"
          >
            {loading ? "…" : t("loginSubmit")}
          </button>
        </form>

        <div className="mt-5 flex items-center justify-center border-t border-slate-100 pt-4">
          <Link
            href="/register"
            className="text-xs font-medium text-[var(--ubma-blue)] hover:underline"
          >
            {t("switchToRegister")}
          </Link>
        </div>
      </section>

      <section className="mt-5 w-full max-w-2xl rounded-3xl border border-slate-200/90 bg-white p-5 shadow-[0_12px_32px_-16px_rgba(15,23,42,0.08)]">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-xs font-bold uppercase tracking-wide text-[var(--text-primary)]">
              Accès rapide — Comptes démo R13
            </h2>
            <p className="text-[11px] text-[var(--text-muted)]">
              Mot de passe unique : <code className="font-mono font-semibold">12345678</code> · 2FA TOTP requise uniquement pour ADMIN
            </p>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-4">
          {DEMO_ACCOUNTS.map((acc) => {
            const selected = email.trim().toLowerCase() === acc.email;
            return (
              <button
                key={acc.email}
                type="button"
                onClick={() => handleSelectDemo(acc.email)}
                className={`flex flex-col items-start gap-1 rounded-xl border p-2.5 text-left transition ${
                  selected
                    ? "border-[#0E8A4E] bg-[#0E8A4E]/5"
                    : "border-slate-200 bg-slate-50/60 hover:border-slate-300 hover:bg-white"
                }`}
              >
                <div className="flex w-full items-center justify-between gap-1">
                  <span className="font-mono text-[11px] font-bold text-[var(--text-primary)]">
                    {acc.roleLabel}
                  </span>
                  {acc.mfa ? (
                    <span className="inline-flex items-center gap-0.5 rounded bg-[var(--ubma-gold-soft)] px-1.5 py-0.5 font-mono text-[9px] font-semibold text-[var(--ubma-gold)]">
                      <ShieldCheck className="h-2.5 w-2.5" />
                      2FA
                    </span>
                  ) : null}
                </div>
                <span className="text-[11px] text-[var(--text-secondary)]">
                  {acc.desc}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {mfaChallenge ? (
        <TotpMfaModal
          mfaToken={mfaChallenge.mfaToken}
          mfaSetupRequired={mfaChallenge.setupRequired}
          initialQrCode={mfaChallenge.qrCode}
          initialOtpauthUri={mfaChallenge.otpauthUri}
          initialSecret={mfaChallenge.totpSecret}
          onSuccess={completeAuth}
          onCancel={() => setMfaChallenge(null)}
        />
      ) : null}
    </main>
  );
}
