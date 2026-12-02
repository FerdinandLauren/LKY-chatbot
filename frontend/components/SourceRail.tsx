"use client";

import { useEffect, useRef } from "react";
import type { Source } from "@/lib/types";

interface Props {
  sources: Source[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onClose?: () => void;
}

const TYPE_LABEL: Record<string, string> = {
  speech: "Speech",
  interview: "Interview",
  article: "Article",
  statement: "Statement",
  "book-excerpt": "Book excerpt",
};

/**
 * Archive HTML and PDFs hard-wrap at ~70 characters, so stored text contains
 * newlines mid-sentence. Collapse single newlines into spaces while keeping
 * blank lines as paragraph breaks.
 */
function reflow(text: string): string {
  return text
    .split(/\n\s*\n/)
    .map((paragraph) => paragraph.replace(/\s*\n\s*/g, " ").trim())
    .filter(Boolean)
    .join("\n\n");
}

export default function SourceRail({ sources, activeId, onSelect, onClose }: Props) {
  const refs = useRef<Record<string, HTMLLIElement | null>>({});

  useEffect(() => {
    if (!activeId) return;
    const node = refs.current[activeId];
    if (node) {
      node.scrollIntoView({ behavior: "smooth", block: "nearest" });
      node.classList.remove("source-highlight");
      // Force a reflow so the animation can restart.
      void node.offsetWidth;
      node.classList.add("source-highlight");
    }
  }, [activeId]);

  return (
    <aside className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-rule px-4 py-3">
        <div>
          <h2 className="text-[0.62rem] uppercase tracking-[0.2em] text-ink-muted">
            Sources
          </h2>
          <p className="mt-0.5 font-mono text-[0.6rem] text-ink-faint">
            {sources.length} passage{sources.length === 1 ? "" : "s"} retrieved
          </p>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="text-[0.65rem] uppercase tracking-[0.14em] text-ink-muted hover:text-ink lg:hidden"
          >
            Close
          </button>
        )}
      </div>

      {sources.length === 0 ? (
        <div className="px-4 py-6">
          <p className="text-[0.8rem] leading-relaxed text-ink-faint">
            Retrieved passages appear here after you ask a question. Each one is a
            verbatim block of text from an archived speech or interview.
          </p>
        </div>
      ) : (
        <ol className="flex-1 overflow-y-auto">
          {sources.map((source) => {
            const active = source.id === activeId;
            return (
              <li
                key={source.id}
                ref={(node) => {
                  refs.current[source.id] = node;
                }}
                className={`border-b border-rule px-4 py-3.5 transition-colors ${
                  active ? "bg-paper-raised" : ""
                }`}
              >
                <button
                  type="button"
                  onClick={() => onSelect(source.id)}
                  className="group w-full text-left"
                  aria-expanded={active}
                >
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[0.62rem] text-accent">
                      [{source.id}]
                    </span>
                    <span className="border border-rule px-1.5 py-[1px] text-[0.56rem] uppercase tracking-[0.12em] text-ink-muted">
                      {TYPE_LABEL[source.source_type] ?? source.source_type}
                    </span>
                    <span className="ml-auto font-mono text-[0.58rem] text-ink-faint">
                      {source.similarity.toFixed(2)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[0.82rem] font-medium leading-snug text-ink">
                    {source.title}
                  </p>
                  <p className="mt-0.5 font-mono text-[0.6rem] text-ink-faint">
                    {source.date}
                    <span className="mx-1">&middot;</span>
                    {source.venue}
                  </p>
                </button>

                <div
                  className={`grid transition-[grid-template-rows] duration-200 ${
                    active ? "grid-rows-[1fr]" : "grid-rows-[0fr]"
                  }`}
                >
                  <div className="overflow-hidden">
                    <p className="excerpt mt-2.5 max-h-56 overflow-y-auto border-l-2 border-rule-strong pl-3 text-[0.76rem] leading-relaxed text-ink-soft">
                      {reflow(source.excerpt)}
                    </p>
                    <div className="mt-2.5 space-y-1 pl-3">
                      <p className="text-[0.62rem] leading-relaxed text-ink-faint">
                        {source.publisher}
                      </p>
                      <a
                        href={source.url}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="inline-flex items-center gap-1 text-[0.64rem] text-accent underline decoration-accent/30 underline-offset-2 hover:decoration-accent"
                      >
                        Open the original record
                        <span aria-hidden>&#8599;</span>
                      </a>
                      <p className="pt-1 text-[0.6rem] leading-relaxed text-ink-muted">
                        {source.license_note}
                      </p>
                    </div>
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </aside>
  );
}
