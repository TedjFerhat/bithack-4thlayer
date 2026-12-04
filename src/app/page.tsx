"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";

export default function HomePage() {
  const { user, ready } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!ready) return;
    router.replace(user ? "/map" : "/login");
  }, [ready, user, router]);

  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <div className="lg-panel rounded-2xl px-6 py-4 text-sm text-[var(--text-secondary)]">
        UBMA · R13 Patrimoine
      </div>
    </main>
  );
}
