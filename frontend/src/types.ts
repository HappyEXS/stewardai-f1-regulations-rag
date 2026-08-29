export interface Source {
  id: number;
  regulation_type: string;
  year: number;
  article: string | null;
  page: number | null;
  source_url: string | null;
  citation: string;
  snippet: string;
  score: number;
  vector_rank: number | null;
  fts_rank: number | null;
}

export interface AskResponse {
  answer: string;
  sources: Source[];
  no_answer: boolean;
  model: string;
  latency_ms: number;
}

export interface AskRequest {
  question: string;
  regulation_types?: string[] | null;
  years?: number[] | null;
  top_k?: number | null;
}
