import type { AskRequest, AskResponse } from "./types";

// Sciezka wzgledna: frontend i API siedza pod tym samym origin,
// wiec nie ma tu ani adresu hosta, ani CORS-u.
const API_BASE = "/api";

export class ApiError extends Error {}

export async function ask(payload: AskRequest): Promise<AskResponse> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new ApiError("Brak połączenia z serwerem StewardAI.");
  }

  if (!response.ok) {
    let detail = `Serwer zwrócił ${response.status}.`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* odpowiedź bez JSON-a — zostaje komunikat ze statusem */
    }
    throw new ApiError(detail);
  }

  return (await response.json()) as AskResponse;
}
