import type { Answer, ChatTurn, Health, ModelCatalog } from "./types";

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function parseError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") return body.detail;
    return JSON.stringify(body);
  } catch {
    return response.statusText || `HTTP ${response.status}`;
  }
}

export async function askQuestion(
  question: string,
  history: ChatTurn[],
  model?: string | null,
): Promise<Answer> {
  const response = await fetch(`${BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      history: history.slice(-6),
      ...(model ? { model } : {}),
    }),
  });
  if (!response.ok) {
    throw new ApiError(await parseError(response), response.status);
  }
  return (await response.json()) as Answer;
}

/**
 * Free models the backend's provider currently reports. The endpoint degrades
 * to the configured list when discovery fails, so a failure here only means
 * the picker is hidden, never that chat stops working.
 */
export async function getModels(): Promise<ModelCatalog> {
  const response = await fetch(`${BASE}/api/models`, { cache: "no-store" });
  if (!response.ok) {
    throw new ApiError(await parseError(response), response.status);
  }
  return (await response.json()) as ModelCatalog;
}

export async function getHealth(): Promise<Health> {
  const response = await fetch(`${BASE}/health`, { cache: "no-store" });
  if (!response.ok) {
    throw new ApiError(await parseError(response), response.status);
  }
  return (await response.json()) as Health;
}
