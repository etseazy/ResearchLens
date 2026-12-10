import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Check, ExternalLink, Loader2, Plus, Settings2 } from "lucide-react";
import { api, ApiError } from "../services/api";
import ErrorNotice from "../components/ErrorNotice";
import type { SearchResult } from "../types";

type AddState = "adding" | "added" | string; // string = error message

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [added, setAdded] = useState<Record<string, AddState>>({});
  const [configured, setConfigured] = useState<boolean | null>(null);
  const [configMessage, setConfigMessage] = useState<string | null>(null);

  // Check provider status up front so the "awaiting configuration" state shows even before a search.
  useEffect(() => {
    api.health().then((h) => {
      setConfigured(h.search_provider_configured);
      if (!h.search_provider_configured) {
        setConfigMessage(
          "No SEMANTIC_SCHOLAR_API_KEY is set in backend/.env. Request a free key at semanticscholar.org/product/api and add it there.",
        );
      }
    }).catch(() => {});
  }, []);

  const run = async () => {
    if (query.trim().length < 2) return;
    setLoading(true);
    setError(null);
    try {
      const r = await api.search(query.trim());
      setConfigured(r.configured);
      setConfigMessage(r.message);
      setResults(r.configured ? r.results : null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Search failed.");
    } finally {
      setLoading(false);
    }
  };

  const add = async (r: SearchResult) => {
    setAdded((a) => ({ ...a, [r.source_id]: "adding" }));
    try {
      await api.importFromUrl(r);
      setAdded((a) => ({ ...a, [r.source_id]: "added" }));
    } catch (e) {
      setAdded((a) => ({ ...a, [r.source_id]: (e as Error).message }));
    }
  };

  return (
    <div className="page">
      <header className="page-head"><h1>Search Papers</h1></header>

      {configured === false && (
        <div className="notice neutral">
          <Settings2 size={18} />
          <div>
            <strong>Search Papers is awaiting configuration</strong>
            <p>{configMessage ?? "Set SEMANTIC_SCHOLAR_API_KEY in backend/.env, then restart the backend."}</p>
          </div>
        </div>
      )}

      <form className="searchbar" onSubmit={(e) => { e.preventDefault(); void run(); }}>
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search Semantic Scholar, e.g. sentence embeddings"
          disabled={configured === false}
        />
        <button className="btn primary" type="submit" disabled={loading || configured === false}>
          {loading ? <Loader2 size={15} className="spin" /> : "Search"}
        </button>
      </form>
      {error && <ErrorNotice message={error} />}
      {results?.length === 0 && <p className="muted">No papers found for “{query}”.</p>}

      <div className="results">
        {results?.map((r) => {
          const state = added[r.source_id];
          return (
            <article key={r.source_id} className="card result">
              <h3>{r.title}</h3>
              <p className="authors">{r.authors.length ? r.authors.slice(0, 6).join(", ") + (r.authors.length > 6 ? " et al." : "") : "Authors unavailable"}</p>
              <p className="meta">{[r.year, r.venue ?? (r.arxiv_id ? `arXiv:${r.arxiv_id}` : null)].filter(Boolean).join(" • ") || "Year unavailable"}</p>
              {r.abstract && <p className="abstract">{r.abstract.length > 420 ? r.abstract.slice(0, 420) + "…" : r.abstract}</p>}
              <div className="actions">
                {r.pdf_url ? (
                  state === "added" ? (
                    <Link className="btn small" to="/"><Check size={14} /> Added, view in Library</Link>
                  ) : (
                    <button className="btn small primary" disabled={state === "adding"} onClick={() => void add(r)}>
                      {state === "adding" ? <Loader2 size={14} className="spin" /> : <Plus size={14} />} Add to Library
                    </button>
                  )
                ) : (
                  <span className="muted small-text">No open-access PDF. Download it yourself and use Import Papers.</span>
                )}
                {r.url && (
                  <a className="btn small" href={r.url} target="_blank" rel="noreferrer">
                    <ExternalLink size={14} /> Source
                  </a>
                )}
              </div>
              {state && state !== "adding" && state !== "added" && <ErrorNotice title="Could not add" message={state} />}
            </article>
          );
        })}
      </div>
    </div>
  );
}
