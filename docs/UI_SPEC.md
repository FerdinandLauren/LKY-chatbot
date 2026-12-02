# UI specification — The LKY Perspective

This documents the interface **as built** in `frontend/`, not an aspiration. Source of truth is
`frontend/tailwind.config.js`, `frontend/app/globals.css` and the components named below.

## 1. Design principles

1. **Provenance is the interface.** The primary UX obligation is that a reader can always tell
   Lee Kuan Yew's actual words from the model's inference. Every visual decision serves this.
2. **Archival, not conversational.** Ruled-paper ground, serif quotations, mono citation ids. It
   should read like a reading room, not a chat app.
3. **Refusal is a feature, presented with dignity.** A "no documented answer" card explains what
   the archive lacks; it is never styled as an error.
4. **Quiet chrome.** No shadows, no gradients on content, one accent used only for provenance
   signals (citation markers, labels, links to originals).
5. **Evidence before prose.** Quotations come first and at larger type; interpretation is
   subordinate and visually fenced off.

## 2. Layout

| Breakpoint | Structure |
| --- | --- |
| `< 1024px` (`lg` below) | Single column. Conversation fills width; a fixed `Sources (n)` button at `bottom-24 right-4` opens a `72vh` bottom sheet with the source rail. |
| `≥ 1024px` (`lg`) | Two columns: conversation `flex-1`, source rail fixed `360px`, separated by `border-l border-rule`. |
| `≥ 1280px` (`xl`) | Source rail widens to `400px`. |

- Shell: `flex h-[100dvh] flex-col` — header, disclaimer strip, then the scrolling region.
- Content column: `max-w-[820px]`, centred, `px-5 sm:px-8`.
- Header/rail container: `max-w-[1400px]`.
- Prose measure is capped at `68ch` via `theme.maxWidth.prose`.

## 3. Colour tokens

Defined once in `tailwind.config.js` and mirrored as CSS custom properties in `globals.css`.

| Token | Hex | Use | Contrast on paper |
| --- | --- | --- | --- |
| `paper` | `#FAF8F4` | Page ground | — |
| `paper.raised` | `#FFFFFF` | Input surface, active source | — |
| `paper.sunken` | `#F2EEE6` | Disclaimer strip, refusal card | — |
| `ink` | `#16181C` | Headings, quotations, primary text | **16.4:1** (AAA) |
| `ink.soft` | `#3D4148` | Body prose, claims | **9.9:1** (AAA) |
| `ink.muted` | `#4F545C` | Labels, secondary prose, metadata | **7.1:1** (AAA) |
| `ink.faint` | `#696F77` | De-emphasised mono metadata | **4.9:1** (AA) |
| `rule` | `#DED8CC` | Hairlines, dividers, borders | — |
| `rule.strong` | `#C4BCAC` | Quote left rule, input border | — |
| `accent` | `#8E3B2E` | Citation markers, provenance labels, links | **6.2:1** (AA) |
| `accent.soft` | `#F3E7E3` | Citation hover, contemporary banner | — |
| `interpretive` | `#F4F1E8` | Interpretation panel | — |
| `interpretive.border` | `#C9BFA8` | Dashed border, rotated marker | — |

Background texture: a 28px repeating horizontal hairline at 9% `rule.strong`, giving the
ruled-paper effect without competing with text.

## 4. Typography

Loaded in `app/layout.tsx` from Google Fonts; wired through CSS variables consumed by
`theme.fontFamily`.

| Role | Family | Variable |
| --- | --- | --- |
| Quotations, headings | Newsreader (serif) | `--font-serif` |
| UI chrome, body | Inter | `--font-sans` |
| Citation ids, metadata | IBM Plex Mono | `--font-mono` |

| Element | Size / leading | Notes |
| --- | --- | --- |
| App title | `1.6rem` → `1.9rem` (`sm`) | serif, `tracking-[-0.01em]` |
| Intro headline | `2rem` → `2.6rem` | serif, `leading-[1.15]`, `max-w-[24ch]` |
| User question echo | `1.28rem` | serif, left `2px` ink rule |
| **Quotation** | `1.03rem` / `1.68` | **serif — the only serif body text** |
| Claim / interpretation prose | `0.88–0.92rem` | sans, `leading-relaxed` |
| Micro-labels | `0.56–0.63rem` | uppercase, `tracking-[0.18em–0.22em]` |
| Mono metadata | `0.58–0.65rem` | dates, similarity, citation ids |

The serif/sans split is load-bearing: **serif = his words, sans = anything else.**

## 5. The documented / interpretation grammar

This is the contract the whole design exists to enforce.

**Documented** (`AnswerCard.tsx`, section `aria-label="Documented statements"`):
- Section label `DOCUMENTED` in `ink.muted`, flanked by a hairline rule, with a count of
  quotations on the right.
- Each claim: sans `0.92rem` in `ink.soft`.
- Each quotation: `border-l-2 border-rule-strong pl-4`, serif, wrapped in typographic curly quotes.
- Caption under the quote: title + date in mono `ink.faint`.

**Interpretation** (`aria-label="AI interpretation"`):
- `border border-dashed border-interpretive-border bg-interpretive px-4 py-3.5`.
- Label includes a rotated 6px square marker plus the words
  `INTERPRETATION · AI INFERENCE, NOT A QUOTATION`.
- Body in sans `0.88rem`, `ink.soft` — deliberately smaller and never serif.

**Uncertainty** (`LIMITS OF THIS ANSWER`): `border-l-2 border-rule-strong pl-3`, `ink.muted`.
**Contemporary caveat**: `border-l-2 border-accent bg-accent-soft/50`, label `PRESENT-DAY QUESTION`.

The three treatments are distinguishable without colour: solid serif rule (documented), dashed
tinted panel (interpretation), thin rule + muted label (limits).

## 6. Components

### `Header.tsx`
Title, subtitle `DOCUMENTED VIEWS OF LEE KUAN YEW · 1923–2015`, a status dot with
`{documents} sources · {chunks} passages`, and a `Method` anchor button.
States: *Connecting* (no health yet), *Backend offline* (accent dot, health request failed),
indexed (green `#4B7A5A` dot).

### `Composer.tsx`
`textarea` with `rows=1`, auto-height to `max-h-40`, `Enter` sends / `Shift+Enter` newlines,
submit button labelled `Ask` → `Reading…` while pending. Disabled while a request is in flight.
Helper line explains the Enter behaviour.

### `AnswerCard.tsx`
Renders one of two shapes:
- **Refusal card**: `NO DOCUMENTED ANSWER` label, serif headline, `refusal_reason`, an
  explanatory sentence, then a list of the closest passages with their similarity scores marked
  "not used as evidence".
- **Answer**: contemporary banner → documented section → interpretation panel → limits → follow-up
  chips → a mono footer with mode (`Model-synthesised` / `Extractive only`),
  `N/N citations verified`, `N unverifiable dropped` (accent) and latency in ms.

### `SourceRail.tsx`
Header with passage count. Each entry: `[S1]` mono id in accent, source-type badge, similarity
score, title, date · venue. Clicking expands a `grid-rows-[0fr]→[1fr]` panel with the full
verbatim excerpt, publisher, a link to the original NAS record, and the licence note. Selecting a
citation scrolls the entry into view and fires the `source-highlight` flash.

### `ChatShell.tsx`
Owns conversation state, the mobile sheet, and the pending skeleton (`PendingState`: four
`pulse-soft` bars plus `Retrieving passages · verifying quotations`, `aria-live="polite"`,
`aria-busy`). Also renders `Intro` (six suggestion chips across leadership, geopolitics,
governance, language, economics, history) and `Method` (three numbered steps: Retrieve → Verify →
Separate).

### States inventory

| State | Where | Treatment |
| --- | --- | --- |
| Empty | `Intro` | Headline + six suggested questions |
| Pending | `PendingState` | Skeleton bars, announced via `aria-live` |
| Success | `AnswerCard` | Documented + interpretation |
| Refusal | `AnswerCard` | Sunken panel, closest-passages list |
| Error | `ChatShell` | `role="alert"`, accent border |
| Backend offline | `Header` | Accent status dot |
| Citation active | `SourceRail` | Raised background + flash animation |

## 7. Citation interaction

1. Every quotation ends with superscript markers, e.g. `[1]`, rendered by `CitationMarkers` with
   `aria-label="Go to source N: {title}"`.
2. Click/Enter sets `activeSource`; on `lg+` the rail scrolls that entry into view and flashes it;
   below `lg` the bottom sheet opens.
3. Hover/focus: `accent.soft` background, `accent` border, visible focus via `:focus-visible`.
4. Markers are `<button>`, so they are keyboard reachable and have a 4px hit padding.

## 8. Motion

- Entry: `fade-rise` 260ms `cubic-bezier(0.22, 1, 0.36, 1)`.
- Loading: `pulse-soft` 1.4s, staggered 120ms per bar.
- Source expansion: 200ms grid-row transition.
- Highlight: `sourceFlash` 1.6s ease-out.
- All disabled under `prefers-reduced-motion: reduce` in `globals.css`.

## 9. Accessibility checklist

- [x] Body text ≥ 7:1; metadata ≥ 4.9:1 (AA).
- [x] Documented vs interpretation distinguishable by structure, not colour alone.
- [x] Citation markers are focusable buttons with descriptive labels.
- [x] Pending state announced with `aria-live="polite"`.
- [x] Errors use `role="alert"`.
- [x] Visible focus rings on all interactive elements.
- [x] Reduced-motion respected.
- [ ] Interpretation panel should be announced as a landmark (`aria-label` present, role could be
      `note`). See `docs/UI_AUDIT.md`.
