"use client";

import type { Answer, Source } from "@/lib/types";

interface Props {
  answer: Answer;
  onCite: (sourceId: string) => void;
  onFollowup: (question: string) => void;
}

function sourceNumber(id: string): string {
  const match = id.match(/(\d+)/);
  return match ? match[1] : id;
}

/**
 * Archive text is hard-wrapped, so a verbatim quote can carry newlines
 * mid-sentence. Reflow for display only; verification already compares
 * whitespace-normalised text.
 */
function reflow(text: string): string {
  return text
    .split(/\n\s*\n/)
    .map((paragraph) => paragraph.replace(/\s*\n\s*/g, " ").trim())
    .filter(Boolean)
    .join("\n\n");
}

function CitationMarkers({
  ids,
  sources,
  onCite,
}: {
  ids: string[];
  sources: Source[];
  onCite: (id: string) => void;
}) {
  return (
    <span className="inline-flex gap-1 align-super">
      {ids.map((id) => {
        const source = sources.find((s) => s.id === id);
        return (
          <button
            key={id}
            type="button"
            className="citation-marker"
            onClick={() => onCite(id)}
            title={source ? `${source.title} (${source.date})` : `Source ${id}`}
            aria-label={`Go to source ${sourceNumber(id)}${source ? `: ${source.title}` : ""}`}
          >
            {sourceNumber(id)}
          </button>
        );
      })}
    </span>
  );
}

export default function AnswerCard({ answer, onCite, onFollowup }: Props) {
  const verified = answer.verification?.verified ?? 0;
  const proposed = answer.verification?.proposed ?? 0;
  const rejected = answer.verification?.rejected ?? 0;
  const weak = answer.confidence === "weak";

  if (answer.refused) {
    return (
      <div className="animate-fade-rise">
        <div className="border border-rule bg-paper-sunken px-5 py-5">
          <p className="text-[0.65rem] uppercase tracking-[0.2em] text-accent">
            No documented answer
          </p>
          <h3 className="mt-2 font-serif text-[1.35rem] leading-snug text-ink">
            The archive does not support an answer to this.
          </h3>
          <p className="mt-2 max-w-prose text-[0.9rem] leading-relaxed text-ink-soft">
            {answer.refusal_reason ??
              "No retrieved passage was close enough to the question to quote from."}
          </p>
          <p className="mt-3 max-w-prose text-[0.78rem] leading-relaxed text-ink-muted">
            A refusal is the intended behaviour here: this tool only reports what
            Lee Kuan Yew is documented to have said, so it withholds an answer
            rather than infer one.
          </p>
        </div>

        {answer.sources.length > 0 && (
          <div className="mt-4">
            <p className="text-[0.65rem] uppercase tracking-[0.18em] text-ink-faint">
              Closest passages retrieved (not used as evidence)
            </p>
            <ul className="mt-2 space-y-1.5">
              {answer.sources.slice(0, 4).map((source) => (
                <li key={source.id}>
                  <button
                    type="button"
                    onClick={() => onCite(source.id)}
                    className="flex w-full items-baseline gap-2 text-left text-[0.8rem] text-ink-muted hover:text-ink"
                  >
                    <span className="font-mono text-[0.65rem] text-ink-faint">
                      {source.similarity.toFixed(2)}
                    </span>
                    <span className="truncate">{source.title}</span>
                    <span className="shrink-0 font-mono text-[0.62rem] text-ink-faint">
                      {source.date.slice(0, 4)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="animate-fade-rise">
      {weak && (
        <div className="mb-5 border border-dashed border-interpretive-border bg-interpretive px-3.5 py-3">
          <p className="text-[0.62rem] uppercase tracking-[0.18em] text-ink-muted">
            Unconfirmed match
          </p>
          <p className="mt-1 text-[0.8rem] leading-relaxed text-ink-soft">
            These passages are topically related to your question, but nothing in
            them closely matches what you asked. Treat them as leads to follow in
            the original record, not as an answer.
          </p>
        </div>
      )}

      {answer.contemporary_note && (
        <div className="mb-5 border-l-2 border-accent bg-accent-soft/50 px-3.5 py-2.5">
          <p className="text-[0.62rem] uppercase tracking-[0.18em] text-accent">
            Present-day question
          </p>
          <p className="mt-1 text-[0.8rem] leading-relaxed text-ink-soft">
            {answer.contemporary_note}
          </p>
        </div>
      )}

      {answer.documented.length > 0 && (
        <section aria-labelledby={`documented-${answer.latency_ms}`}>
          <div className="flex items-center gap-3">
            <h2
              id={`documented-${answer.latency_ms}`}
              className="text-[0.63rem] uppercase tracking-[0.2em] text-ink-muted"
            >
              Documented
            </h2>
            <span className="h-px flex-1 bg-rule" aria-hidden />
            <span className="font-mono text-[0.62rem] text-ink-faint">
              {answer.documented.length} quotation
              {answer.documented.length === 1 ? "" : "s"}
            </span>
          </div>

          <div className="mt-4 space-y-6">
            {answer.documented.map((claim, index) => {
              const source = answer.sources.find(
                (s) => s.id === claim.source_ids[0],
              );
              return (
                <figure key={index} className="m-0">
                  {claim.claim && (
                    <p className="text-[0.92rem] leading-relaxed text-ink-soft">
                      {claim.claim}
                    </p>
                  )}
                  <blockquote className={claim.claim ? "mt-2 border-l-2 border-rule-strong pl-4" : "m-0 border-l-2 border-rule-strong pl-4"}>
                    <p className="font-serif text-[1.03rem] leading-[1.68] text-ink">
                      &ldquo;{reflow(claim.quote)}&rdquo;
                      <CitationMarkers
                        ids={claim.source_ids}
                        sources={answer.sources}
                        onCite={onCite}
                      />
                    </p>
                  </blockquote>
                  {source && (
                    <figcaption className="mt-1.5 pl-4 font-mono text-[0.62rem] leading-relaxed text-ink-faint">
                      {source.title}
                      <span className="mx-1.5">&middot;</span>
                      {source.date}
                    </figcaption>
                  )}
                </figure>
              );
            })}
          </div>
        </section>
      )}

      {answer.interpretation && (
        <aside
          role="note"
          aria-label="AI interpretation, not a quotation"
          className="mt-6 border border-dashed border-interpretive-border bg-interpretive px-4 py-3.5"
        >
          <p className="flex items-center gap-2 text-[0.62rem] uppercase tracking-[0.18em] text-ink-muted">
            <span
              aria-hidden
              className="inline-block h-[6px] w-[6px] rotate-45 bg-interpretive-border"
            />
            Interpretation &middot; AI inference, not a quotation
          </p>
          <p className="mt-2 max-w-prose text-[0.88rem] leading-relaxed text-ink-soft">
            {answer.interpretation}
          </p>
        </aside>
      )}

      {answer.uncertainty && (
        <div className="mt-4 border-l-2 border-rule-strong pl-3">
          <p className="text-[0.62rem] uppercase tracking-[0.18em] text-ink-muted">
            Limits of this answer
          </p>
          <p className="mt-1 max-w-prose text-[0.8rem] leading-relaxed text-ink-muted">
            {answer.uncertainty}
          </p>
        </div>
      )}

      {answer.followups.length > 0 && (
        <div className="mt-5">
          <p className="text-[0.62rem] uppercase tracking-[0.18em] text-ink-faint">
            Related questions
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {answer.followups.map((question) => (
              <button
                key={question}
                type="button"
                onClick={() => onFollowup(question)}
                className="border border-rule px-2.5 py-1 text-left text-[0.76rem] text-ink-soft transition-colors hover:border-rule-strong hover:bg-paper-raised"
              >
                {question}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="mt-5 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-rule pt-3 font-mono text-[0.6rem] uppercase tracking-[0.1em] text-ink-faint">
        <span>{answer.mode === "llm" ? "Model-synthesised" : "Extractive only"}</span>
        <span aria-hidden>&middot;</span>
        <span>{weak ? "unconfirmed" : "confirmed"}</span>
        <span aria-hidden>&middot;</span>
        <span>
          {verified}/{proposed || verified} citation{verified === 1 ? "" : "s"} verified
        </span>
        {rejected > 0 && (
          <>
            <span aria-hidden>&middot;</span>
            <span className="text-accent">{rejected} unverifiable dropped</span>
          </>
        )}
        {answer.model && (
          <>
            <span aria-hidden>&middot;</span>
            <span className="normal-case tracking-normal">{answer.model}</span>
          </>
        )}
        <span aria-hidden>&middot;</span>
        <span>{answer.latency_ms} ms</span>
      </div>
    </div>
  );
}
