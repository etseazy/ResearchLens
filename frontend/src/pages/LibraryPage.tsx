import { Link } from "react-router-dom";
import { ExternalLink, Loader2 } from "lucide-react";
import { api } from "../services/api";
import { usePapers } from "../services/hooks";
import ErrorNotice from "../components/ErrorNotice";
import type { Paper } from "../types";

function StatusBadge({ status }: { status: Paper["status"] }) {
  if (status === "processing")
    return <span className="badge processing"><Loader2 size={12} className="spin" /> Indexing</span>;
  if (status === "failed") return <span className="badge failed">Failed</span>;
  return <span className="badge indexed">Indexed</span>;
}

export default function LibraryPage() {
  const { papers, error } = usePapers();

  return (
    <div className="page">
      <header className="page-head">
        <h1>Library</h1>
        <Link className="btn primary" to="/import">Import papers</Link>
      </header>
      {error && <ErrorNotice message={error} />}
      {papers === null && !error && <p className="muted">Loading…</p>}
      {papers?.length === 0 && (
        <div className="empty">
          <h2>Your library is empty</h2>
          <p>Import a research PDF, or find one with Search Papers.</p>
          <Link className="btn primary" to="/import">Import a paper</Link>
        </div>
      )}
      <div className="grid">
        {papers?.map((p) => (
          <article key={p.id} className="card paper">
            <div className="paper-top">
              <StatusBadge status={p.status} />
              <a className="icon-link" href={api.pdfUrl(p.id)} target="_blank" rel="noreferrer" title="Open PDF">
                <ExternalLink size={16} />
              </a>
            </div>
            <h3>{p.title}</h3>
            <p className="authors">{p.authors.length ? p.authors.join(", ") : "Authors not found"}</p>
            <p className="meta">
              {p.year ?? "Year not found"}
              {p.pages > 0 && ` • ${p.pages} pages`}
            </p>
            {p.status === "failed" && <p className="fail-text">{p.error}</p>}
            {p.status === "indexed" && (
              <div className="actions">
                <Link className="btn small primary" to={`/chat/${p.id}`}>Chat</Link>
                <Link className="btn small" to={`/insights/${p.id}`}>Insights</Link>
                <Link className="btn small" to={`/citations/${p.id}`}>Citations</Link>
              </div>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
