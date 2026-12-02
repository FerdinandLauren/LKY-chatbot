"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, askQuestion, getModels } from "@/lib/api";
import type { Answer, ChatTurn, ModelInfo } from "@/lib/types";
import AnswerCard from "./AnswerCard";
import Composer from "./Composer";
import Header from "./Header";
import SourceRail from "./SourceRail";

const SUGGESTIONS = [
  {
    topic: "Leadership",
    question: "What did Lee Kuan Yew say makes a good leader?",
  },
  {
    topic: "Geopolitics",
    question: "How did he describe the competition between China and the United States?",
  },
  {
    topic: "Governance",
    question: "Why did he think integrity was essential to government?",
  },
  {
    topic: "Language",
    question: "Why did he believe Singaporeans needed both English and Mandarin?",
  },
  {
    topic: "Economics",
    question: "What did he say Singapore had to do to stay ahead as an aviation hub?",
  },
  {
    topic: "History",
    question: "What did he say about India's prospects when it opened its economy?",
  },
];

type Entry =
  | { kind: "user"; id: string; text: string }
  | { kind: "answer"; id: string; answer: Answer }
  | { kind: "error"; id: string; message: string };

let counter = 0;
const nextId = () => `m${++counter}`;

export default function ChatShell() {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [pending, setPending] = useState<string | null>(null);
  const [activeSource, setActiveSource] = useState<string | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [model, setModel] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let active = true;
    getModels()
      .then((catalog) => {
        if (!active) return;
        setModels(catalog.models);
        setModel((current) => current ?? catalog.default);
      })
      .catch(() => {
        // Chat still works with the server-side default when discovery fails.
      });
    return () => {
      active = false;
    };
  }, []);

  const latestSources = useMemo(() => {
    // Bind the rail to the most recent answer *or* refusal. A refusal must
    // clear the rail; otherwise the previous answer's evidence sits beside a
    // "no documented answer" card, which reads as if it supported it.
    for (let i = entries.length - 1; i >= 0; i -= 1) {
      const entry = entries[i];
      if (entry.kind === "answer") return entry.answer.sources;
    }
    return [];
  }, [entries]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [entries.length, pending]);

  const history: ChatTurn[] = useMemo(
    () =>
      entries
        .filter((e): e is Extract<Entry, { kind: "user" }> => e.kind === "user")
        .slice(-6)
        .map((e) => ({ role: "user" as const, content: e.text })),
    [entries],
  );

  const submit = useCallback(
    async (question: string) => {
      const trimmed = question.trim();
      if (!trimmed || pending) return;
      setEntries((prev) => [...prev, { kind: "user", id: nextId(), text: trimmed }]);
      setPending(trimmed);
      setActiveSource(null);
      try {
        const answer = await askQuestion(trimmed, history, model);
        setEntries((prev) => [...prev, { kind: "answer", id: nextId(), answer }]);
      } catch (error) {
        const message =
          error instanceof ApiError
            ? error.message
            : "Could not reach the backend. Is it running on port 8000?";
        setEntries((prev) => [...prev, { kind: "error", id: nextId(), message }]);
      } finally {
        setPending(null);
      }
    },
    [history, pending, model],
  );

  const handleCite = useCallback((id: string) => {
    setActiveSource(id);
    if (window.innerWidth < 1024) setSheetOpen(true);
  }, []);

  return (
    <div className="flex h-[100dvh] flex-col">
      <Header />

      <div className="border-b border-rule bg-paper-sunken/60">
        <p className="mx-auto max-w-[1400px] px-5 py-2 text-[0.7rem] leading-relaxed text-ink-muted sm:px-8">
          Quotations are verbatim from public National Archives records. Anything
          outside a quoted block is labelled AI interpretation.
        </p>
      </div>

      <div className="flex min-h-0 flex-1">
        <main className="flex min-h-0 flex-1 flex-col">
          <div className="flex-1 overflow-y-auto">
            <div className="mx-auto max-w-[820px] px-5 py-8 sm:px-8">
              {entries.length === 0 && !pending && (
                <Intro onPick={submit} />
              )}

              <div className="space-y-9">
                {entries.map((entry) => {
                  if (entry.kind === "user") {
                    return (
                      <div key={entry.id} className="animate-fade-rise">
                        <p className="text-[0.6rem] uppercase tracking-[0.2em] text-ink-faint">
                          You asked
                        </p>
                        <p className="mt-1.5 border-l-2 border-ink pl-4 font-serif text-[1.28rem] leading-snug text-ink">
                          {entry.text}
                        </p>
                      </div>
                    );
                  }
                  if (entry.kind === "error") {
                    return (
                      <div
                        key={entry.id}
                        className="border border-accent/40 bg-accent-soft/50 px-4 py-3"
                        role="alert"
                      >
                        <p className="text-[0.62rem] uppercase tracking-[0.18em] text-accent">
                          Request failed
                        </p>
                        <p className="mt-1 text-[0.85rem] leading-relaxed text-ink-soft">
                          {entry.message}
                        </p>
                      </div>
                    );
                  }
                  return (
                    <AnswerCard
                      key={entry.id}
                      answer={entry.answer}
                      onCite={handleCite}
                      onFollowup={submit}
                    />
                  );
                })}

                {pending && <PendingState />}
              </div>

              {entries.length > 0 && <Method />}
              <div ref={bottomRef} className="h-2" />
            </div>
          </div>

          <Composer
            onSubmit={submit}
            disabled={pending !== null}
            models={models}
            model={model}
            onModelChange={setModel}
          />
        </main>

        <div className="hidden w-[360px] shrink-0 border-l border-rule bg-paper xl:w-[400px] lg:block">
          <SourceRail
            sources={latestSources}
            activeId={activeSource}
            onSelect={setActiveSource}
          />
        </div>
      </div>

      {latestSources.length > 0 && (
        <button
          type="button"
          onClick={() => setSheetOpen(true)}
          className="fixed bottom-24 right-4 z-30 border border-rule-strong bg-paper-raised px-3 py-2 font-mono text-[0.62rem] uppercase tracking-[0.12em] text-ink-soft shadow-sm lg:hidden"
        >
          Sources ({latestSources.length})
        </button>
      )}

      {sheetOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button
            type="button"
            aria-label="Close sources"
            className="absolute inset-0 bg-ink/25"
            onClick={() => setSheetOpen(false)}
          />
          <div className="absolute inset-x-0 bottom-0 h-[72vh] border-t border-rule-strong bg-paper shadow-xl">
            <SourceRail
              sources={latestSources}
              activeId={activeSource}
              onSelect={setActiveSource}
              onClose={() => setSheetOpen(false)}
            />
          </div>
        </div>
      )}
    </div>
  );
}

function PendingState() {
  return (
    <div className="animate-fade-rise" aria-live="polite" aria-busy="true">
      <div className="flex items-center gap-3">
        <span className="text-[0.63rem] uppercase tracking-[0.2em] text-ink-muted">
          Searching the archive
        </span>
        <span className="h-px flex-1 bg-rule" aria-hidden />
      </div>
      <div className="mt-4 space-y-2.5">
        {[92, 78, 85, 60].map((width, index) => (
          <div
            key={index}
            className="h-3 animate-pulse-soft bg-rule/70"
            style={{ width: `${width}%`, animationDelay: `${index * 120}ms` }}
          />
        ))}
      </div>
      <p className="mt-4 font-mono text-[0.6rem] uppercase tracking-[0.1em] text-ink-faint">
        Retrieving passages &middot; verifying quotations
      </p>
    </div>
  );
}

function Intro({ onPick }: { onPick: (question: string) => void }) {
  return (
    <div className="animate-fade-rise pb-10">
      <p className="text-[0.62rem] uppercase tracking-[0.22em] text-accent">
        A research instrument
      </p>
      <h2 className="mt-3 max-w-[24ch] font-serif text-[2rem] leading-[1.15] tracking-[-0.01em] text-ink sm:text-[2.6rem]">
        Ask what he actually said, and see the passage that proves it.
      </h2>
      <p className="mt-4 max-w-prose text-[0.95rem] leading-relaxed text-ink-soft">
        Every answer is assembled from archived speeches and interviews held by the
        National Archives of Singapore. The tool retrieves the passages first,
        quotes them exactly, and refuses when the record does not cover your
        question &mdash; rather than inventing a plausible position.
      </p>

      <div className="mt-8">
        <p className="text-[0.62rem] uppercase tracking-[0.2em] text-ink-faint">
          Start with a documented theme
        </p>
        <div className="mt-3 grid gap-px overflow-hidden border border-rule bg-rule sm:grid-cols-2">
          {SUGGESTIONS.map((item) => (
            <button
              key={item.question}
              type="button"
              onClick={() => onPick(item.question)}
              className="group bg-paper px-4 py-3.5 text-left transition-colors hover:bg-paper-raised focus-visible:bg-paper-raised focus-visible:outline-none"
            >
              <span className="text-[0.58rem] uppercase tracking-[0.16em] text-accent">
                {item.topic}
              </span>
              <span className="mt-1 block text-[0.86rem] leading-snug text-ink-soft group-hover:text-ink">
                {item.question}
              </span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

function Method() {
  return (
    <section id="method" className="mt-14 border-t border-rule pt-6">
      <h2 className="text-[0.62rem] uppercase tracking-[0.2em] text-ink-muted">
        How this works
      </h2>
      <div className="mt-3 grid gap-5 sm:grid-cols-3">
        <div>
          <p className="font-mono text-[0.6rem] text-accent">01 &middot; Retrieve</p>
          <p className="mt-1 text-[0.78rem] leading-relaxed text-ink-muted">
            Your question is embedded and matched against passages from a curated
            corpus of public speeches and interviews.
          </p>
        </div>
        <div>
          <p className="font-mono text-[0.6rem] text-accent">02 &middot; Verify</p>
          <p className="mt-1 text-[0.78rem] leading-relaxed text-ink-muted">
            Any quotation the model proposes is checked against the stored text. A
            quote that is not verbatim is dropped and counted.
          </p>
        </div>
        <div>
          <p className="font-mono text-[0.6rem] text-accent">03 &middot; Separate</p>
          <p className="mt-1 text-[0.78rem] leading-relaxed text-ink-muted">
            Documented statements stay in quoted blocks. Inferences sit in a dashed
            panel and are never presented as his words.
          </p>
        </div>
      </div>
    </section>
  );
}
