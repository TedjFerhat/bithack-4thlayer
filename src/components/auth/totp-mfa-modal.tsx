"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Check, Copy, RefreshCw, ShieldCheck, X } from "lucide-react";
import QRCode from "qrcode";
import {
  ApiError,
  mfaSetupApi,
  mfaVerifyApi,
  type AuthTokenResponse,
  type MfaSetupResponse,
} from "@/lib/api";
import { useI18n } from "@/lib/i18n";

interface TotpMfaModalProps {
  mfaToken: string;
  mfaSetupRequired: boolean;
  initialQrCode?: string | null;
  initialOtpauthUri?: string | null;
  initialSecret?: string | null;
  onSuccess: (response: AuthTokenResponse) => void;
  onCancel: () => void;
}

export function TotpMfaModal({
  mfaToken,
  mfaSetupRequired,
  initialQrCode,
  initialOtpauthUri,
  initialSecret,
  onSuccess,
  onCancel,
}: TotpMfaModalProps) {
  const { t } = useI18n();
  const [setupData, setSetupData] = useState<MfaSetupResponse | null>(() => {
    if (initialSecret && initialOtpauthUri) {
      return {
        secret: initialSecret,
        totp_secret: initialSecret,
        otpauth_uri: initialOtpauthUri,
        qr_png_base64: initialQrCode ?? "",
        qr_code: initialQrCode ?? "",
      };
    }
    return null;
  });
  const [fallbackQrUrl, setFallbackQrUrl] = useState<string>("");
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadingSetup, setLoadingSetup] = useState(
    !(initialSecret && initialOtpauthUri),
  );
  const [copied, setCopied] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [setupAttempt, setSetupAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    if (initialSecret && initialOtpauthUri && setupAttempt === 0) {
      setSetupData({
        secret: initialSecret,
        totp_secret: initialSecret,
        otpauth_uri: initialOtpauthUri,
        qr_png_base64: initialQrCode ?? "",
        qr_code: initialQrCode ?? "",
      });
      setLoadingSetup(false);
      if (!initialQrCode && initialOtpauthUri) {
        QRCode.toDataURL(initialOtpauthUri, { width: 220, margin: 1 })
          .then((url) => {
            if (!cancelled) setFallbackQrUrl(url);
          })
          .catch(() => {
            return;
          });
      }
      return () => {
        cancelled = true;
      };
    }

    setLoadingSetup(true);
    setErrorMsg(null);
    mfaSetupApi(mfaToken)
      .then(async (res) => {
        if (cancelled) return;
        setSetupData(res);
        if (!res.qr_png_base64 && !res.qr_code && res.otpauth_uri) {
          const generated = await QRCode.toDataURL(res.otpauth_uri, {
            width: 220,
            margin: 1,
          });
          if (!cancelled) setFallbackQrUrl(generated);
        }
      })
      .catch((err) => {
        if (cancelled) return;
        setErrorMsg(
          err instanceof ApiError ? err.message : "Impossible d'initialiser TOTP.",
        );
      })
      .finally(() => {
        if (!cancelled) setLoadingSetup(false);
      });
    return () => {
      cancelled = true;
    };
  }, [
    mfaToken,
    initialQrCode,
    initialOtpauthUri,
    initialSecret,
    setupAttempt,
  ]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const cleaned = code.replace(/\D/g, "").slice(0, 6);
    if (cleaned.length !== 6) {
      setErrorMsg("Code à 6 chiffres requis.");
      return;
    }
    setLoading(true);
    setErrorMsg(null);
    try {
      const result = await mfaVerifyApi(mfaToken, cleaned);
      onSuccess(result);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Code TOTP invalide.");
    } finally {
      setLoading(false);
    }
  }

  async function handleCopySecret() {
    if (!setupData?.secret) return;
    await navigator.clipboard.writeText(setupData.secret);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  const qrBase64 = setupData?.qr_png_base64 || setupData?.qr_code || "";
  const qrSrc = qrBase64 ? `data:image/png;base64,${qrBase64}` : fallbackQrUrl;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="mfa-modal-title"
    >
      <div className="lg-modal w-full max-w-md rounded-2xl p-6">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--ubma-gold-soft)] text-[var(--ubma-gold)]">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <h2
                id="mfa-modal-title"
                className="text-base font-semibold text-[var(--text-primary)]"
              >
                {t("mfaTitle")}
              </h2>
              <p className="text-xs text-[var(--text-secondary)]">
                {mfaSetupRequired ? t("mfaSetupSubtitle") : t("mfaVerifySubtitle")}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label={t("cancel")}
            className="flex h-9 w-9 items-center justify-center rounded-lg text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-5 space-y-3">
          {loadingSetup && !setupData ? (
            <div className="flex h-44 items-center justify-center rounded-xl border border-[var(--glass-border-subtle)] text-xs text-[var(--text-muted)]">
              …
            </div>
          ) : setupData ? (
            <div className="flex flex-col items-center gap-3 rounded-xl border border-[var(--glass-border-subtle)] p-4">
              {qrSrc ? (
                <img
                  src={qrSrc}
                  alt="QR Google Authenticator UBMAsys"
                  className="h-40 w-40 rounded-lg bg-white p-1.5"
                />
              ) : null}
              <div className="w-full space-y-1">
                <span className="text-[11px] font-medium text-[var(--text-muted)]">
                  {t("mfaSecretLabel")}
                </span>
                <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--glass-border-subtle)] px-3 py-2">
                  <code className="truncate font-mono text-xs text-[var(--text-primary)]">
                    {setupData.secret}
                  </code>
                  <button
                    type="button"
                    onClick={handleCopySecret}
                    className="flex items-center gap-1 text-xs font-medium text-[var(--ubma-emerald)]"
                  >
                    {copied ? (
                      <Check className="h-3.5 w-3.5" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-2 rounded-xl border border-[var(--glass-border-subtle)] p-4 text-xs text-[var(--text-muted)]">
              <button
                type="button"
                onClick={() => setSetupAttempt((c) => c + 1)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--glass-border-subtle)] px-3 py-1.5 text-xs font-semibold text-[var(--text-primary)]"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                <span>Réessayer</span>
              </button>
            </div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div className="space-y-1.5">
            <label
              htmlFor="totp-code-input"
              className="block text-xs font-medium text-[var(--text-secondary)]"
            >
              {t("mfaCodeLabel")}
            </label>
            <input
              id="totp-code-input"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
              placeholder="000000"
              className="tabular-nums w-full rounded-xl border border-[var(--glass-border-specular)] bg-transparent px-4 py-3 text-center font-mono text-xl tracking-[0.4em] text-[var(--text-primary)] outline-none focus:border-[var(--ubma-emerald)]"
              autoFocus
            />
          </div>

          {errorMsg ? (
            <p className="rounded-xl bg-[var(--ubma-crimson-soft)] px-3 py-2 text-xs font-medium text-[var(--ubma-crimson)]">
              {errorMsg}
            </p>
          ) : null}

          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={onCancel}
              className="lg-chip min-h-[44px] rounded-xl px-4 text-xs font-medium text-[var(--text-secondary)]"
            >
              {t("cancel")}
            </button>
            <button
              type="submit"
              disabled={loading}
              className="min-h-[44px] rounded-xl bg-[var(--ubma-emerald-strong)] px-5 text-xs font-semibold text-white transition hover:opacity-95 disabled:opacity-50"
            >
              {loading ? "…" : t("mfaConfirm")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
