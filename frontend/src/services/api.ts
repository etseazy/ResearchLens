import type { ChatResponse, Citations, Insights, Paper, SearchResponse, SearchResult } from "../types";

const BASE = "/api";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, init);
  } catch {
    throw new ApiError("Cannot reach the ResearchLens backend. Is it running on port 8000?", 0);
  }
  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* non-JSON error body */
    }
    if (!detail && (res.status === 500 || res.status === 502 || res.status === 504)) {
      detail = "Cannot reach the ResearchLens backend. Is it running on port 8000?";
    }
    throw new ApiError(detail || res.statusText, res.status);
  }
  return res.json() as Promise<T>;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  health: () => request<{ search_provider_configured: boolean }>("/health"),
  listPapers: () => request<Paper[]>("/papers"),
  uploadPaper: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Paper>("/papers/upload", { method: "POST", body: form });
  },
  importFromUrl: (r: SearchResult) =>
    request<Paper>(
      "/papers/import-url",
      json("POST", {
        pdf_url: r.pdf_url,
        title: r.title,
        authors: r.authors,
        year: r.year,
        venue: r.venue,
        doi: r.doi,
        arxiv_id: r.arxiv_id,
        abstract: r.abstract,
        url: r.url,
      }),
    ),
  updatePaper: (
    id: string,
    patch: Partial<Pick<Paper, "title" | "authors" | "year" | "venue" | "doi" | "arxiv_id">>,
  ) => request<Paper>(`/papers/${id}`, json("PATCH", patch)),
  chat: (id: string, question: string) => request<ChatResponse>(`/papers/${id}/chat`, json("POST", { question })),
  insights: (id: string, refresh = false) => request<Insights>(`/papers/${id}/insights?refresh=${refresh}`),
  citations: (id: string) => request<Citations>(`/papers/${id}/citations`),
  search: (q: string) => request<SearchResponse>(`/search?q=${encodeURIComponent(q)}&limit=10`),
  pdfUrl: (id: string) => `${BASE}/papers/${id}/pdf`,
  pdfUrlAtPage: (id: string, page: number) => `${BASE}/papers/${id}/pdf#page=${page}`,
};
