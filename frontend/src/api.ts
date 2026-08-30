import type { AskRequest, AskResponse, ReadyResponse } from "./types";

// Ścieżka względna: frontend i API siedzą pod tym samym origin,
// więc nie ma tu ani adresu hosta, ani CORS-u.
const API_BASE = "/api";

export class ApiError extends Error {}

async function readDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
  } catch {
    /* odpowiedź bez JSON-a — zostaje komunikat ze statusem */
  }
  return `HTTP ${response.status}`;
}

export async function ask(payload: AskRequest): Promise<AskResponse> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new ApiError("network");
  }
  if (!response.ok) throw new ApiError(await readDetail(response));
  return (await response.json()) as AskResponse;
}

/** Stan indeksu. Cichy błąd: pasek statusu ma znikać, a nie krzyczeć. */
export async function ready(): Promise<ReadyResponse | null> {
  try {
    const response = await fetch(`${API_BASE}/ready`);
    if (!response.ok) return null;
    return (await response.json()) as ReadyResponse;
  } catch {
    return null;
  }
}
