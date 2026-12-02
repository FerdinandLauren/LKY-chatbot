"use client";

import { useState } from "react";
import type { ModelInfo } from "@/lib/types";

interface Props {
  onSubmit: (value: string) => void;
  disabled: boolean;
  models?: ModelInfo[];
  model?: string | null;
  onModelChange?: (id: string) => void;
}

export default function Composer({
  onSubmit,
  disabled,
  models = [],
  model = null,
  onModelChange,
}: Props) {
  const [value, setValue] = useState("");

  function submit() {
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    onSubmit(trimmed);
    setValue("");
  }

  const known = models.some((entry) => entry.id === model);

  return (
    <form
      className="border-t border-rule bg-paper/95 px-5 py-4 backdrop-blur sm:px-8"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <div className="mx-auto max-w-[820px]">
        {models.length > 0 && onModelChange ? (
          <div className="mb-2 flex items-center justify-between gap-3">
            <label
              htmlFor="model"
              className="font-mono text-[0.58rem] uppercase tracking-[0.16em] text-ink-faint"
            >
              Model
            </label>
            <select
              id="model"
              value={model ?? ""}
              onChange={(event) => onModelChange(event.target.value)}
              disabled={disabled}
              className="max-w-[70%] truncate border border-rule bg-paper-raised px-2 py-1 font-mono text-[0.68rem] text-ink-soft focus:border-ink-soft focus:outline-none disabled:opacity-50"
            >
              {model && !known ? <option value={model}>{model}</option> : null}
              {models.map((entry) => (
                <option key={entry.id} value={entry.id}>
                  {entry.label}
                </option>
              ))}
            </select>
          </div>
        ) : null}
        <label htmlFor="question" className="sr-only">
          Ask about Lee Kuan Yew&apos;s documented views
        </label>
        <div className="flex items-end gap-2 border border-rule-strong bg-paper-raised px-3 py-2 transition-colors focus-within:border-ink-soft">
          <textarea
            id="question"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                submit();
              }
            }}
            rows={1}
            placeholder="Ask about leadership, geopolitics, economics, language, governance&hellip;"
            className="max-h-40 min-h-[38px] flex-1 resize-none bg-transparent py-1.5 text-[0.95rem] leading-relaxed text-ink outline-none placeholder:text-ink-faint"
            disabled={disabled}
          />
          <button
            type="submit"
            disabled={disabled || !value.trim()}
            className="mb-0.5 shrink-0 bg-ink px-4 py-2 text-[0.7rem] font-medium uppercase tracking-[0.16em] text-paper transition-opacity hover:opacity-85 disabled:cursor-not-allowed disabled:opacity-35"
          >
            {disabled ? "Reading\u2026" : "Ask"}
          </button>
        </div>
        <p className="mt-2 text-[0.68rem] leading-relaxed text-ink-faint">
          Answers quote only the archived sources below. Press Enter to send,
          Shift&nbsp;+&nbsp;Enter for a new line.
        </p>
      </div>
    </form>
  );
}
