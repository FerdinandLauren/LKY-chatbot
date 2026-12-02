"use client";

import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api";
import type { Health } from "@/lib/types";

export default function Header() {
  const [health, setHealth] = useState<Health | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getHealth()
      .then((h) => {
        if (!cancelled) setHealth(h);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const ready = health?.index_ready ?? false;

  return (
    <header className="border-b border-rule bg-paper/80 backdrop-blur-sm">
      <div className="mx-auto flex max-w-[1400px] items-baseline justify-between gap-6 px-5 py-5 sm:px-8">
        <div className="min-w-0">
          <h1 className="font-serif text-[1.6rem] leading-none tracking-[-0.01em] text-ink sm:text-[1.9rem]">
            The LKY Perspective
          </h1>
          <p className="mt-2 text-[0.72rem] uppercase tracking-[0.18em] text-ink-muted">
            Documented views of Lee Kuan Yew &middot; 1923&ndash;2015
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-3">
          <span
            className="hidden items-center gap-2 text-[0.7rem] uppercase tracking-[0.14em] text-ink-muted sm:flex"
            title={
              health
                ? `${health.documents} documents, ${health.chunks} passages indexed`
                : undefined
            }
          >
            <span
              aria-hidden
              className={`h-[6px] w-[6px] rounded-full ${
                failed
                  ? "bg-accent"
                  : ready
                    ? "bg-[#4B7A5A]"
                    : "bg-ink-faint"
              }`}
            />
            {failed
              ? "Backend offline"
              : health
                ? `${health.documents} sources \u00b7 ${health.chunks} passages`
                : "Connecting"}
          </span>
          <a
            href="#method"
            className="rounded-sm border border-rule px-3 py-1.5 text-[0.7rem] uppercase tracking-[0.14em] text-ink-soft transition-colors hover:border-rule-strong hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            Method
          </a>
        </div>
      </div>
    </header>
  );
}
