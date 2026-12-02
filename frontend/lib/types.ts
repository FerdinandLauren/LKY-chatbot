export type SourceType = "speech" | "interview" | "article" | "statement" | "book-excerpt";

export interface Source {
  id: string;
  doc_id: string;
  title: string;
  date: string;
  venue: string;
  publisher: string;
  source_type: string;
  url: string;
  license_note: string;
  chunk_index: number;
  excerpt: string;
  similarity: number;
  cited: boolean;
}

export interface DocumentedClaim {
  claim: string;
  quote: string;
  source_ids: string[];
  verified: boolean;
}

export interface Answer {
  question: string;
  mode: "llm" | "extractive";
  refused: boolean;
  refusal_reason: string | null;
  confidence: "supported" | "weak";
  documented: DocumentedClaim[];
  interpretation: string;
  uncertainty: string;
  contemporary_note: string;
  sources: Source[];
  followups: string[];
  verification: Record<string, number>;
  latency_ms: number;
  /** Model that actually produced the answer, when an LLM was used. */
  model?: string | null;
}

export interface ModelInfo {
  id: string;
  label: string;
  context_window: number | null;
  max_output_tokens: number | null;
  vision: boolean;
  tools: boolean;
  reasoning: boolean;
}

export interface ModelCatalog {
  models: ModelInfo[];
  default: string | null;
  source: "provider" | "configured";
  error: string | null;
}

export interface Health {
  status: "ok" | "degraded";
  documents: number;
  chunks: number;
  embedding_model: string;
  llm_mode: string;
  index_ready: boolean;
}

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}
