"""Pydantic schemas shared by the API, the pipeline and the evaluation harness."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SourceType = Literal["speech", "interview", "article", "statement", "book-excerpt"]


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)
    top_k: int | None = Field(default=None, ge=1, le=12)


class SourceOut(BaseModel):
    """A retrieved passage, presented to the reader as evidence."""

    id: str
    doc_id: str
    title: str
    date: str
    venue: str
    publisher: str
    source_type: str
    url: str
    license_note: str
    chunk_index: int
    excerpt: str
    similarity: float
    cited: bool = False


class DocumentedClaim(BaseModel):
    """A statement attributed to Lee Kuan Yew, backed by a verbatim quote."""

    claim: str
    quote: str
    source_ids: list[str]
    verified: bool = True


class AnswerResponse(BaseModel):
    question: str
    mode: Literal["llm", "extractive"]
    refused: bool = False
    refusal_reason: str | None = None
    # "supported": the evidence demonstrably answers the question.
    # "weak": passages are topically related but the tool cannot confirm they
    #         answer it. Extractive mode uses this instead of guessing.
    confidence: Literal["supported", "weak"] = "supported"
    documented: list[DocumentedClaim] = Field(default_factory=list)
    interpretation: str = ""
    uncertainty: str = ""
    contemporary_note: str = ""
    sources: list[SourceOut] = Field(default_factory=list)
    followups: list[str] = Field(default_factory=list)
    verification: dict[str, int] = Field(default_factory=dict)
    latency_ms: int = 0


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    documents: int
    chunks: int
    embedding_model: str
    llm_mode: str
    index_ready: bool
