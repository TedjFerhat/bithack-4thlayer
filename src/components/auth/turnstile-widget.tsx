"use client";

import { useEffect, useId, useRef } from "react";

declare global {
  interface Window {
    turnstile?: {
      render: (
        container: HTMLElement,
        options: {
          sitekey: string;
          theme?: "dark" | "light" | "auto";
          callback?: (token: string) => void;
          "expired-callback"?: () => void;
          "error-callback"?: () => void;
        },
      ) => string;
      reset: (widgetId: string) => void;
      remove: (widgetId: string) => void;
    };
  }
}

interface TurnstileWidgetProps {
  theme: "dark" | "light";
  onVerify: (token: string) => void;
  onExpire?: () => void;
}

export function TurnstileWidget({
  theme,
  onVerify,
  onExpire,
}: TurnstileWidgetProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const widgetIdRef = useRef<string | null>(null);
  const onVerifyRef = useRef(onVerify);
  const onExpireRef = useRef(onExpire);
  const reactId = useId();

  useEffect(() => {
    onVerifyRef.current = onVerify;
    onExpireRef.current = onExpire;
  }, [onVerify, onExpire]);

  useEffect(() => {
    const siteKey =
      process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY ||
      "1x00000000000000000000AA";
    let cancelled = false;

    function removeActiveWidget() {
      const widgetId = widgetIdRef.current;
      widgetIdRef.current = null;
      const container = containerRef.current;
      if (!widgetId || !window.turnstile) return;
      if (!container || !container.isConnected || container.childElementCount === 0) {
        return;
      }
      try {
        window.turnstile.remove(widgetId);
      } catch {
        return;
      }
    }

    function renderWidget() {
      if (cancelled || !containerRef.current || !window.turnstile) return;
      removeActiveWidget();
      widgetIdRef.current = window.turnstile.render(containerRef.current, {
        sitekey: siteKey,
        theme,
        callback: (token) => onVerifyRef.current(token),
        "expired-callback": () => {
          onVerifyRef.current("");
          onExpireRef.current?.();
        },
        "error-callback": () => {
          onVerifyRef.current("");
        },
      });
    }

    if (window.turnstile) {
      renderWidget();
    } else {
      const existing = document.querySelector<HTMLScriptElement>(
        'script[src^="https://challenges.cloudflare.com/turnstile/v0/api.js"]',
      );
      if (existing) {
        existing.addEventListener("load", renderWidget, { once: true });
      } else {
        const script = document.createElement("script");
        script.src =
          "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
        script.async = true;
        script.defer = true;
        script.addEventListener("load", renderWidget, { once: true });
        document.head.appendChild(script);
      }
    }

    return () => {
      cancelled = true;
      removeActiveWidget();
    };
  }, [theme, reactId]);

  return (
    <div className="flex min-h-[68px] items-center justify-center rounded-xl border border-[var(--glass-border-subtle)] bg-[var(--glass-chip-fill)] px-3 py-2">
      <div ref={containerRef} />
    </div>
  );
}
