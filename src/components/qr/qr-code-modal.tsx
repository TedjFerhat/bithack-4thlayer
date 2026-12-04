"use client";

import { useEffect, useRef, useState } from "react";
import QRCode from "qrcode";
import { Download, Printer, QrCode as QrIcon, X } from "lucide-react";

export interface QrCodeModalProps {
  open: boolean;
  title: string;
  codeLabel: string;
  subtitle?: string;
  qrValue: string;
  downloadLabel?: string;
  printLabel?: string;
  onClose: () => void;
}

export function QrCodeModal({
  open,
  title,
  codeLabel,
  subtitle,
  qrValue,
  downloadLabel = "Télécharger PNG",
  printLabel = "Imprimer l'affiche",
  onClose,
}: QrCodeModalProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [pngDataUrl, setPngDataUrl] = useState<string>("");

  useEffect(() => {
    if (!open || !qrValue) return;
    let active = true;

    if (canvasRef.current) {
      void QRCode.toCanvas(canvasRef.current, qrValue, {
        width: 240,
        margin: 2,
        errorCorrectionLevel: "H",
        color: {
          dark: "#0b1220",
          light: "#ffffff",
        },
      });
    }

    QRCode.toDataURL(qrValue, {
      width: 600,
      margin: 2,
      errorCorrectionLevel: "H",
      color: {
        dark: "#0b1220",
        light: "#ffffff",
      },
    })
      .then((url) => {
        if (active) setPngDataUrl(url);
      })
      .catch(() => {
        if (active) setPngDataUrl("");
      });

    return () => {
      active = false;
    };
  }, [open, qrValue]);

  if (!open) return null;

  function handleDownloadPng() {
    const url =
      pngDataUrl || (canvasRef.current ? canvasRef.current.toDataURL("image/png") : "");
    if (!url) return;
    const slug = codeLabel
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9-_]+/g, "-")
      .replace(/^-+|-+$/g, "");
    const a = document.createElement("a");
    a.href = url;
    a.download = `ubmasys-qr-${slug || "code"}.png`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function handlePrintPoster() {
    const url =
      pngDataUrl || (canvasRef.current ? canvasRef.current.toDataURL("image/png") : "");
    if (!url) return;
    const win = window.open("", "_blank", "width=680,height=820");
    if (!win) {
      window.print();
      return;
    }
    const origin = window.location.origin;
    win.document.write(`<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8" />
  <title>UBMAsys — ${codeLabel}</title>
  <style>
    body { margin: 0; padding: 36px; font-family: system-ui, sans-serif; color: #0b1220; background: #ffffff; display: flex; justify-content: center; }
    .poster { border: 2px solid #0e8a4e; border-radius: 24px; padding: 36px; max-width: 460px; width: 100%; text-align: center; }
    .logo { height: 64px; width: auto; object-fit: contain; margin-bottom: 12px; }
    .brand { font-size: 22px; font-weight: 800; letter-spacing: -0.02em; margin: 0; }
    .sub { font-size: 13px; color: #475569; margin: 4px 0 20px; }
    .code { display: inline-block; background: #f1f5f9; border-radius: 10px; padding: 6px 14px; font-family: monospace; font-size: 16px; font-weight: 700; color: #0b4f8a; margin-bottom: 8px; }
    .title { font-size: 18px; font-weight: 700; margin: 6px 0 18px; }
    .qr { width: 260px; height: 260px; margin: 0 auto 16px; display: block; }
    .url { font-family: monospace; font-size: 11px; color: #475569; word-break: break-all; }
  </style>
</head>
<body>
  <div class="poster">
    <img src="${origin}/ubmasys-logo.png" alt="UBMAsys" class="logo" />
    <p class="brand">UBMAsys</p>
    <p class="sub">Faculté de Technologie · Université Badji Mokhtar Annaba</p>
    <div class="code">${codeLabel}</div>
    <p class="title">${title}</p>
    <img src="${url}" alt="QR ${codeLabel}" class="qr" />
    <p class="url">${qrValue}</p>
  </div>
  <script>window.onload = function() { window.print(); };</script>
</body>
</html>`);
    win.document.close();
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className="lg-modal w-full max-w-md space-y-4 rounded-3xl p-6">
        <div className="flex items-start justify-between gap-3 border-b border-[var(--glass-border-subtle)] pb-3">
          <div className="flex items-center gap-3">
            <img
              src="/ubmasys-logo.png"
              alt="UBMAsys"
              className="h-9 w-auto shrink-0 object-contain"
            />
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <QrIcon className="h-3.5 w-3.5 text-[var(--ubma-emerald)]" />
                <span className="font-mono text-xs font-bold text-[var(--ubma-blue)]">
                  {codeLabel}
                </span>
              </div>
              <h2 className="font-display truncate text-base font-bold text-[var(--text-primary)]">
                {title}
              </h2>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Fermer"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {subtitle ? (
          <p className="text-center text-xs text-[var(--text-secondary)]">
            {subtitle}
          </p>
        ) : null}

        <div className="flex flex-col items-center justify-center rounded-2xl border border-[var(--glass-border-subtle)] bg-white p-4">
          <canvas
            ref={canvasRef}
            width={240}
            height={240}
            className="h-[220px] w-[220px]"
          />
          <p className="mt-2 max-w-full truncate font-mono text-[11px] text-slate-600">
            {qrValue}
          </p>
        </div>

        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <button
            type="button"
            onClick={handleDownloadPng}
            className="inline-flex min-h-[42px] items-center justify-center gap-2 rounded-xl bg-[var(--ubma-emerald-strong)] px-4 text-xs font-semibold text-white transition hover:opacity-95"
          >
            <Download className="h-4 w-4" />
            <span>{downloadLabel}</span>
          </button>

          <button
            type="button"
            onClick={handlePrintPoster}
            className="inline-flex min-h-[42px] items-center justify-center gap-2 rounded-xl border border-[var(--glass-border-specular)] bg-[var(--bg-elevated)] px-4 text-xs font-semibold text-[var(--text-primary)] transition hover:border-[var(--ubma-blue)]"
          >
            <Printer className="h-4 w-4 text-[var(--ubma-blue)]" />
            <span>{printLabel}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
