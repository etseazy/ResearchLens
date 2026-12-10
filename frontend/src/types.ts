export interface Paper {
  id: string;
  title: string;
  authors: string[];
  year: string | null;
  filename: string;
  pages: number;
  status: "processing" | "indexed" | "failed";
  error: string | null;
  doi: string | null;
  arxiv_id: string | null;
  abstract: string | null;
  venue: string | null;
  url: string | null;
  source: "upload" | "semantic_scholar";
  chunk_count: number;
  added_at: string;
}

export interface Evidence {
  citation_id: number;
  chunk_id: string;
  paper_id: string;
  title: string;
  page: number;
  text: string;
  score: number;
  raw_score: number;
}

export type AnswerStatus = "verified" | "partially_verified" | "insufficient_evidence";

export interface UnverifiedStatement {
  text: string;
  reason: string;
}

export interface RetrievalStats {
  semantic_hits: number;
  bm25_hits: number;
  fused_candidates: number;
  reranked: number;
  selected: number;
  top_rerank_score: number | null;
}

export interface ChatResponse {
  status: AnswerStatus;
  answer: string;
  evidence: Evidence[];
  citations_used: number[];
  removed_invalid_citations: number[];
  unverified_statements: UnverifiedStatement[];
  retrieval: RetrievalStats;
}

export interface InsightSection {
  key: string;
  title: string;
  status: AnswerStatus | "error";
  text: string;
  evidence: Evidence[];
  citations_used: number[];
  unverified_statements: UnverifiedStatement[];
  error: string | null;
}

export interface Insights {
  paper_id: string;
  sections: InsightSection[];
  generated_at: string;
}

export interface Citations {
  paper_id: string;
  ieee: string;
  apa: string;
  mla: string;
  missing_fields: string[];
}

export interface SearchResult {
  source_id: string;
  title: string;
  authors: string[];
  year: string | null;
  abstract: string | null;
  venue: string | null;
  doi: string | null;
  arxiv_id: string | null;
  url: string | null;
  pdf_url: string | null;
}

export interface SearchResponse {
  configured: boolean;
  provider: string;
  message: string | null;
  results: SearchResult[];
}
