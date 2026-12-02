# UI audit — The LKY Perspective

An honest critique of the interface as implemented. Findings are ranked **Blocker** (breaks the
core promise or excludes users), **Should-fix** (real friction), **Nice-to-have** (polish).
Every finding names the file and the line it critiques.

---

## Fixed during this audit

### A1 · `ink-faint` failed contrast at the sizes it was used — **Blocker** → resolved

`ink-faint` was `#9AA0A8`, which is **2.5:1** on the paper background. It was used for mono
metadata at `0.58rem`–`0.7rem` in `ChatShell.tsx`, `AnswerCard.tsx` and `SourceRail.tsx` — well
below the 4.5:1 required for normal text, and at sizes where thin strokes lose legibility.

**Fix applied:** `ink.faint` → `#696F77` (4.9:1, AA) and `ink.muted` → `#4F545C` (7.1:1, AAA) in
`tailwind.config.js` and `globals.css`. `SourceRail.tsx` licence note also moved off
`text-ink-faint/80` (which compounded the problem with 80% alpha) to solid `text-ink-muted`.

---

## Blocker

### B1 · Long excerpts are unbounded and can swamp the rail — **Blocker**

`SourceRail.tsx` renders `{source.excerpt}` in full with `white-space: pre-wrap`. A chunk is up to
~900 characters, but PDF-extracted sources retain hard line breaks, and an expanded entry can push
every other source out of view. On a 400px rail this produces a wall of text with no way to
collapse what you have already read other than clicking the header again.

**Fix:** clamp the collapsed preview to ~4 lines and keep the full text behind an explicit
"Show full passage" toggle, or wrap the excerpt in `max-h-56 overflow-y-auto`. Prefer the latter —
it preserves the archival "read the whole block" affordance without breaking layout.

### B2 · No focus management when the mobile sheet opens — **Blocker**

`ChatShell.tsx` opens the bottom sheet by rendering a fixed overlay. Nothing moves focus into it,
nothing traps focus, and closing it does not return focus to the citation marker that opened it.
Keyboard and screen-reader users are left with focus behind a modal-looking overlay.

**Fix:** on open, focus the sheet's close button; on close, restore focus to the triggering
citation; add `role="dialog" aria-modal="true"` and a focus trap. Alternatively use a native
`<dialog>` element, which gives focus handling and Escape for free.

### B3 · The documented/interpretation distinction is not announced — **Blocker**

The core product promise is that a reader can always tell his words from the model's. Visually this
is well handled (serif + solid rule vs dashed tinted panel). For a screen-reader user, both are
just `<section aria-label="...">` with prose inside; the serif/sans split is invisible, and the
word "Interpretation" appears only as text inside a `<p>`, not as structure.

**Fix:** in `AnswerCard.tsx`, render the interpretation block as
`<aside role="note" aria-label="AI interpretation, not a quotation">` and prefix the documented
section with a visually-hidden heading such as `<h2 class="sr-only">Documented quotations</h2>`.
Also put `aria-labelledby` on both sections pointing at their visible labels.

---

## Should-fix

### S1 · Refusal card hides the reason's structure

`AnswerCard.tsx` prints `answer.refusal_reason` as one paragraph. The model's refusal reasons are
often two distinct statements — *what was asked* vs *what the archive contains* — and running them
together makes a careful answer read as a hedge.

**Fix:** render `refusal_reason` with `whitespace-pre-line` so paragraph breaks survive, and keep
the "a refusal is the intended behaviour" sentence visually separate (it already is).

### S2 · Similarity scores are shown without units or explanation

`SourceRail.tsx` prints `{source.similarity.toFixed(2)}` and the refusal card lists scores above
the passages. A reader has no way to know whether `0.62` is good. It reads as a confidence score
attached to the quotation, which it is not.

**Fix:** add `title="Cosine similarity to your question"` and, in the rail header, one line of
explanation. Consider showing a thin bar instead of a bare number.

### S3 · Follow-up chips can overflow the column

`AnswerCard.tsx` renders follow-ups in `flex flex-wrap gap-2` with no width constraint. A long
model-generated question becomes a full-width chip that wraps awkwardly.

**Fix:** `max-w-full` on each chip plus `truncate` with a `title` attribute, or clamp follow-up
questions to ~80 characters server-side.

### S4 · Pending skeleton implies streaming that never happens

`PendingState` shows four bars of decreasing width and the label *Retrieving passages · verifying
quotations*. The response arrives in one piece — nothing streams. The skeleton is honest about
*what* is happening but visually mimics token streaming, which sets a false expectation about
latency.

**Fix:** keep the skeleton, drop the varying widths (which read as text lines appearing), and use
a single progress caption with elapsed time after ~3 seconds.

### S5 · No recovery path when the backend dies mid-conversation

`ChatShell.tsx` catches the error and appends an error card, but the header's health status is
fetched once on mount and never refreshed. The header can still read "12 sources · 219 passages"
while every subsequent request fails.

**Fix:** re-poll `getHealth()` after a failed request, or set a `degraded` flag in state when a
request throws and reflect it in the header dot.

### S6 · `Intro` suggestions are not focus-visible

The six suggestion buttons use `focus-visible:bg-paper-raised` but no ring, while the header's
`Method` button has an explicit outline. Inconsistent focus treatment across the app.

**Fix:** apply the same `focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2
focus-visible:outline-accent` to the suggestion buttons and follow-up chips.

---

## Nice-to-have

### N1 · Typographic quotes are hardcoded in JSX

`AnswerCard.tsx` wraps quotes in literal `&ldquo;` / `&rdquo;`. If a source quotation already
begins or ends with quotation marks (common in the NYT interview, which has `Q:` / `Mr Lee:`
dialogue), the result is doubled punctuation.

**Fix:** trim leading/trailing quote characters from `claim.quote` server-side, or conditionally
omit the wrappers.

### N2 · No way to copy a citation

A research tool should let you take the reference away. There is no copy affordance on the
caption or the rail entry.

**Fix:** a small copy button writing `"{title}" ({date}), National Archives of Singapore, {url}`.

### N3 · Date formatting is raw ISO

Dates render as `2010-09-01`. For a historical reading experience `1 September 2010` reads better
and matches how the archive itself labels records.

**Fix:** format in `AnswerCard`/`SourceRail` with `Intl.DateTimeFormat("en-GB", {day:"numeric",
month:"long", year:"numeric"})`.

### N4 · The `Method` section is below the fold and unlinked from the answer

`Method` renders after the conversation, and the header's `Method` button is an anchor to it. Once
a conversation is long, the anchor lands at the bottom of the transcript rather than explaining the
answer the user is looking at.

**Fix:** move `Method` above the composer, or make it a disclosure that opens in place.

### N5 · No empty-source state after a refusal with zero retrieval

If retrieval returns nothing at all (empty index is a 503, but a threshold refusal with no
sources is possible), the rail keeps showing the *previous* answer's sources, because
`latestSources` walks backwards to the last `answer` entry. Stale evidence beside a refusal is
actively misleading.

**Fix:** track the active answer id and derive sources from it, so a refusal clears the rail.

---

## Summary

| Rank | Count | Themes |
| --- | --- | --- |
| Blocker | 3 | contrast (fixed), unbounded excerpts, focus management, announced semantics |
| Should-fix | 6 | refusal structure, score legibility, chip overflow, skeleton honesty, degraded state, focus consistency |
| Nice-to-have | 5 | quote wrapping, copy citation, date format, method placement, stale sources |

The strongest part of the current design is the documented/interpretation grammar — it is
structurally distinct, not just colour-coded, which is the right call. The weakest part is
everything around *state*: stale sources, unrefreshed health, and a modal without focus handling.
Those are the fixes worth doing first.
