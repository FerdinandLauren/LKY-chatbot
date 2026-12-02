# The LKY Perspective — MVP Requirements

## Product summary and core user problem

The LKY Perspective is an AI chatbot that answers questions about leadership, geopolitics, economics, history, and governance using retrieval-augmented generation over a curated corpus of Lee Kuan Yew’s documented speeches, interviews, and articles. Users need a reliable way to explore this material without confusing Lee Kuan Yew’s documented views with an AI-generated analysis or with unsupported claims. The product must therefore ground factual answers in retrievable evidence, expose citations and historical context, distinguish documentation from interpretation, and explicitly decline questions the corpus cannot support. It is a research aid, not an authority that fills evidence gaps with plausible-sounding text.

## Personas

- **Student/researcher:** Wants to investigate a question, compare passages, verify wording, and follow citations to the underlying source. Values precision, dates, provenance, and a clear indication of uncertainty.
- **Policy-curious professional:** Wants a fast, understandable briefing on a leadership or policy issue and may ask a contemporary question that requires applying historical ideas. Values concise answers, transparent interpretation, and an honest boundary around what the corpus does not establish.

## User flows

1. **Supported question:** The user submits a question. The system retrieves relevant corpus chunks, generates an answer only from sufficient evidence, labels documented statements and interpretation separately, and displays source citations with dates and context.
2. **Corpus gap:** The user submits a question for which retrieval yields insufficient support. The system says that the corpus does not provide enough evidence, explains the limitation where useful, and does not invent an answer, source, quote, or citation.
3. **Contemporary question requiring interpretation:** The user asks what Lee Kuan Yew’s ideas might imply for a current issue. The system identifies the historical evidence, labels the resulting application as AI interpretation, states that it is not a documented statement by Lee Kuan Yew, and communicates uncertainty.
4. **Inspect a citation:** The user selects a citation. The system shows the cited source’s title, source type, date or date precision, relevant context, and the exact stored passage used. The displayed quote must be traceable to the stored source text.

## Functional requirements

- **FR-1 — Corpus ingestion:** The system shall ingest only approved corpus items and preserve a stable source ID, title, author, source type, publication or delivery date, provenance metadata, and stored text. **Acceptance criterion:** Given an approved source, when ingestion completes, then its text and required metadata are retrievable by stable source ID; given an unapproved or malformed item, when ingestion runs, then it is rejected or quarantined and cannot support an answer.

- **FR-2 — Preprocessing and provenance:** The system shall normalize text for retrieval while retaining the original text and recording transformations, including missing or uncertain metadata. **Acceptance criterion:** Given a processed source, when a user inspects it, then the original and retrieval text remain distinguishable and every derived segment points to its source ID and location.

- **FR-3 — Chunking:** The system shall split sources into retrievable chunks with stable chunk IDs and sufficient overlap or boundary context to preserve meaning. **Acceptance criterion:** Given any indexed chunk, when it is returned, then it identifies its source and position, and its text is an exact substring or explicitly defined normalized span of the stored source text.

- **FR-4 — Embedding and vector storage:** The system shall create embeddings for indexed chunks and store them with chunk ID, embedding-model/version metadata, and corpus version. **Acceptance criterion:** Given a completed indexing run, when the vector store is queried by a valid embedding, then each result includes its chunk ID, similarity score, and corpus/model metadata; re-indexing produces a distinguishable corpus version.

- **FR-5 — Retrieval:** The system shall retrieve evidence relevant to the user’s question and apply a configurable sufficiency threshold before generation. **Acceptance criterion:** Given a supported test question, when retrieval runs, then it returns ranked chunks from the corpus; given an unsupported test question, when no result meets the threshold, then generation is not allowed to present a supported factual answer.

- **FR-6 — Grounded generation:** The system shall generate answers from retrieved evidence and must not use mocked answers, fabricated sources, fabricated quotes, or citations not returned by retrieval. **Acceptance criterion:** Given retrieved evidence, when an answer is generated, then every factual claim presented as documented is supported by retrieved text; with no sufficient evidence, the system refuses or qualifies rather than filling the gap.

- **FR-7 — Citation integrity:** Every claim in the documented section shall map to at least one retrieved source ID, and every cited quote shall be a verbatim substring of that source’s stored text. **Acceptance criterion:** Given any generated answer, when citation validation runs, then unsupported documented claims or non-verbatim quotes cause the answer to be rejected, revised, or clearly marked unavailable.

- **FR-8 — Documented versus interpretation:** The response shall visibly separate documented statements from AI interpretation. **Acceptance criterion:** Given a contemporary or analytical question, when the answer includes application or synthesis, then that content appears under an interpretation label and explicitly states that it is not a documented Lee Kuan Yew statement; documented content remains separately cited.

- **FR-9 — Uncertainty and refusal:** The system shall communicate retrieval uncertainty, ambiguous dates, conflicting evidence, and corpus limitations, and shall refuse unsupported questions. **Acceptance criterion:** Given insufficient, conflicting, or ambiguous evidence, when an answer is shown, then the relevant uncertainty is stated; given a question outside corpus support, then the response does not assert an answer as fact and does not generate a substitute citation.

- **FR-10 — Historical context:** The system shall surface source date, date precision, source type, and relevant historical context when available. **Acceptance criterion:** Given a cited passage, when citation details are opened, then the user sees its date or an explicit unknown/approximate status, source type, and context metadata without the system inventing missing values.

- **FR-11 — Conversation history:** The system shall retain the current conversation’s questions and answers so follow-up questions can resolve references while preserving grounding. **Acceptance criterion:** Given a follow-up such as “what about that period?”, when the system answers, then it uses conversation context plus newly retrieved evidence, and citations still identify the evidence for the current response.

## Non-functional requirements

- **NFR-1 — Local runnability:** A developer shall be able to run ingestion, indexing, and the chat application locally from documented setup instructions without requiring a proprietary hosted runtime.
- **NFR-2 — Configurable provider:** The LLM provider, embedding provider, model identifiers, retrieval threshold, and top-k setting shall be configurable without changing application logic.
- **NFR-3 — Integrity and safety:** No response may claim a source, quote, date, or URL that is absent from the corpus metadata or stored text. Validation failures must be visible in logs and must not silently produce an answer.
- **NFR-4 — Latency:** For a warm local index, at least 95% of supported single-turn responses shall begin displaying within 8 seconds on the documented reference hardware; retrieval alone shall complete within 2 seconds for at least 95% of requests.
- **NFR-5 — Accessibility:** The interface shall support keyboard navigation, visible focus, readable contrast, semantic labels, and citation inspection without relying on hover or color alone.
- **NFR-6 — Maintainability:** Ingestion, preprocessing, indexing, retrieval, generation, citation validation, and presentation shall have separable responsibilities and automated tests for refusal and citation integrity.
- **NFR-7 — Cost control:** The system shall expose token, embedding, and request usage sufficiently to estimate cost per answer and shall support local or low-cost model configuration for development.

## Out of scope for the MVP

- Claims that Lee Kuan Yew held views not represented in the curated corpus.
- General web search, live news retrieval, or automatic corpus expansion.
- Legal, medical, financial, or political advice; autonomous policy recommendations.
- Voice, multilingual translation, user accounts, collaborative annotations, and social sharing.
- Fine-tuning a model on the corpus, autonomous browsing, and guaranteed answers to current events.
- Citation links to external locations unless those URLs are supplied as verified corpus metadata; no invented URLs.

## Definition of done

- [ ] The approved corpus ingests with stable IDs, provenance, dates, source types, and preserved original text.
- [ ] Preprocessing, chunking, embedding, vector storage, and corpus versioning are reproducible and tested.
- [ ] Supported-question tests demonstrate relevant retrieval, grounded generation, and valid citations.
- [ ] Unsupported-question tests demonstrate refusal without mocked answers or fabricated sources.
- [ ] Contemporary-question tests visibly separate documented evidence from AI interpretation and state uncertainty.
- [ ] Citation inspection exposes exact stored passages and historical context without invented metadata.
- [ ] Follow-up questions use conversation history while maintaining current-response citations.
- [ ] Local setup works from clean documented instructions; provider and model settings are configurable.
- [ ] Accessibility checks, latency measurements, cost instrumentation, and automated integrity tests meet the NFRs.
- [ ] No known path can silently display an unvalidated factual answer, quote, source, or citation.
