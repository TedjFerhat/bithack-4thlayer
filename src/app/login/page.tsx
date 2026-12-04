"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Building2, Lock, Mail, Moon, Sun } from "lucide-react";
import { DemoAccountChips } from "@/components/auth/demo-account-chips";
import { TotpMfaModal } from "@/components/auth/totp-mfa-modal";
import { TurnstileWidget } from "@/components/auth/turnstile-widget";
import { ApiError, loginApi, type AuthTokenResponse } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n, type Locale } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";

const UBMA_DOMAIN_REGEX = /^[^\s@]+@univ-annaba\.dz$/i;

export default function LoginPage() {
  const { t, locale, setLocale } = useI18n();
  const { theme, toggleTheme } = useTheme();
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
    <main className="flex min-h-screen flex-col items-center justify-center px-4 py-8">
      <div className="mb-5 flex w-full max-w-xl items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--ubma-emerald-soft)] text-[var(--ubma-emerald)]">
            <Building2 className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold text-[var(--text-primary)]">
              {t("brandTitle")}
            </p>
            <p className="text-xs text-[var(--text-muted)]">
              {t("brandSubtitle")}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          {(["fr", "ar", "en"] as Locale[]).map((code) => (
            <button
              key={code}
              type="button"
              onClick={() => setLocale(code)}
              className={`lg-chip min-h-[36px] rounded-lg px-2.5 font-mono text-xs font-semibold uppercase ${
                locale === code
                  ? "border-[var(--ubma-emerald)] text-[var(--ubma-emerald)]"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              {code}
            </button>
          ))}
          <button
            type="button"
            onClick={toggleTheme}
            aria-label="Theme"
            className="lg-chip flex h-9 w-9 items-center justify-center rounded-lg text-[var(--text-secondary)]"
          >
            {theme === "dark" ? (
              <Sun className="h-4 w-4" />
            ) : (
              <Moon className="h-4 w-4" />
            )}
          </button>
        </div>
      </div>

      <section className="lg-panel w-full max-w-xl rounded-3xl p-6 sm:p-8">
        <header className="space-y-1">
          <h1 className="text-xl font-semibold tracking-tight text-[var(--text-primary)]">
            {t("loginTitle")}
          </h1>
          <p className="text-sm text-[var(--text-secondary)]">
            {t("loginSubtitle")}
          </p>
        </header>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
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
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={t("emailPlaceholder")}
                className="min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent ps-10 pe-3.5 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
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
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="min-h-[44px] w-full rounded-xl border border-[var(--glass-border-subtle)] bg-transparent ps-10 pe-3.5 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
              />
            </div>
          </div>

          <TurnstileWidget
            theme={theme}
            onVerify={setTurnstileToken}
            onExpire={() => setTurnstileToken("")}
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
            className="min-h-[46px] w-full rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-sm font-semibold text-white transition hover:opacity-95 disabled:opacity-50"
          >
            {loading ? "…" : t("loginSubmit")}
          </button>
        </form>

        <div className="mt-5 flex items-center justify-end">
          <Link
            href="/register"
            className="text-xs font-medium text-[var(--ubma-blue)] hover:underline"
          >
            {t("switchToRegister")}
          </Link>
        </div>

        <div className="mt-6 border-t border-[var(--glass-border-subtle)] pt-5">
          <DemoAccountChips
            title={t("demoAccountsTitle")}
            onSelect={(demoEmail, demoPass) => {
              setEmail(demoEmail);
              setPassword(demoPass);
              setErrorMsg(null);
            }}
          />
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
