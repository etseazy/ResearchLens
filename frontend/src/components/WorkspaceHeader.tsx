import { Link, useLocation } from "react-router-dom";
import { FileText } from "lucide-react";
import { usePdfViewer } from "../services/pdfViewer";
import type { Paper } from "../types";

interface Props {
  papers: Paper[] | null;
  indexed: Paper[];
  paper: Paper | null;
  onSelect: (id: string) => void;
}

const TABS = [
  { base: "/chat", label: "Chat" },
  { base: "/insights", label: "Insights" },
  { base: "/citations", label: "Citations" },
] as const;

/** The per-paper workspace bar shown at the top of Chat, Insights and Citations: identifies which
 *  paper is under discussion, and lets the user move between the three views without losing it. */
export default function WorkspaceHeader({ papers, indexed, paper, onSelect }: Props) {
  const location = useLocation();
  const { open } = usePdfViewer();

  if (papers === null) return <p className="muted">Loading your library…</p>;
  if (!paper) {
    const busy = papers.some((p) => p.status === "processing");
    return (
      <div className="empty">
        <h2>{busy ? "Your paper is still being indexed" : "No indexed papers yet"}</h2>
        <p>{busy ? "This page unlocks as soon as indexing finishes." : "Import a PDF to start working with it."}</p>
        {!busy && <Link className="btn primary" to="/import">Import a paper</Link>}
      </div>
    );
  }

  return (
    <div className="workspace-header">
      <div className="workspace-id">
        <select
          className="workspace-select"
          value={paper.id}
          onChange={(e) => onSelect(e.target.value)}
          aria-label="Switch paper"
        >
          {indexed.map((p) => (
            <option key={p.id} value={p.id}>{p.title}</option>
          ))}
        </select>
        <p className="workspace-meta">
          {paper.authors.length ? paper.authors.slice(0, 3).join(", ") + (paper.authors.length > 3 ? ", et al." : "") : "Authors not found"}
          {paper.year ? ` • ${paper.year}` : ""}
          {paper.venue ? ` • ${paper.venue}` : paper.arxiv_id ? ` • arXiv:${paper.arxiv_id}` : ""}
        </p>
      </div>
      <button className="btn small" onClick={() => open(paper.id, paper.title)}>
        <FileText size={14} /> View PDF
      </button>
      <nav className="workspace-tabs" aria-label="Paper workspace">
        {TABS.map((t) => (
          <Link
            key={t.base}
            to={`${t.base}/${paper.id}`}
            className={"workspace-tab" + (location.pathname.startsWith(t.base) ? " active" : "")}
          >
            {t.label}
          </Link>
        ))}
      </nav>
    </div>
  );
}
