"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Lock, Mail } from "lucide-react";
import { TotpMfaModal } from "@/components/auth/totp-mfa-modal";
import { TurnstileWidget } from "@/components/auth/turnstile-widget";
import { ApiError, loginApi, type AuthTokenResponse } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n, type Locale } from "@/lib/i18n";

const UBMA_DOMAIN_REGEX = /^[^\s@]+@univ-annaba\.dz$/i;

export default function LoginPage() {
  const { t, locale, setLocale } = useI18n();
  const { setSession } = useAuth();
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [turnstileToken, setTurnstileToken] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [mfaChallenge, setMfaChallenge] = useState<{
    mfaToken: string;
    setupRequired: boolean;
  } | null>(null);

  const emailInvalid =
    email.trim().length > 0 && !UBMA_DOMAIN_REGEX.test(email.trim());

  function completeAuth(res: AuthTokenResponse) {
    if (res.access_token && res.user) {
      setSession({
        accessToken: res.access_token,
        refreshToken: res.refresh_token,
        user: res.user,
      });
      router.replace("/map");
    }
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
          <p className="mt-0.5 text-xs text-[var(--text-muted)]">
            {t("brandSubtitle")}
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
                placeholder="prenom.nom@univ-annaba.dz"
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
            onVerify={(tok) => {
              if (!mfaChallenge) setTurnstileToken(tok);
            }}
            onExpire={() => {
              if (!mfaChallenge) setTurnstileToken("");
            }}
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

      {mfaChallenge ? (
        <TotpMfaModal
          mfaToken={mfaChallenge.mfaToken}
          mfaSetupRequired={mfaChallenge.setupRequired}
          onSuccess={completeAuth}
          onCancel={() => setMfaChallenge(null)}
        />
      ) : null}
    </main>
  );
}
