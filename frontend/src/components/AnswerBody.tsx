import { useRef, useState } from "react";
import { AlertTriangle, ChevronDown } from "lucide-react";
import { usePdfViewer } from "../services/pdfViewer";
import type { AnswerStatus, Evidence, RetrievalStats, UnverifiedStatement } from "../types";

function CitedText({ text, valid, onCite }: { text: string; valid: Set<number>; onCite: (n: number) => void }) {
  const parts = text.split(/(\[\d+\])/g);
  return (
    <p className="answer-text">
      {parts.map((part, i) => {
        const m = part.match(/^\[(\d+)\]$/);
        if (m && valid.has(Number(m[1]))) {
          const n = Number(m[1]);
          return (
            <button key={i} className="cite" onClick={() => onCite(n)} aria-label={`Show evidence ${n}`}>
              {n}
            </button>
          );
        }
        return <span key={i}>{part}</span>;
      })}
    </p>
  );
}

interface Props {
  idPrefix: string;
  text: string;
  status: AnswerStatus;
  evidence: Evidence[];
  citationsUsed: number[];
  unverified: UnverifiedStatement[];
  removedInvalid?: number[];
  stats?: RetrievalStats;
}

export default function AnswerBody({ idPrefix, text, status, evidence, citationsUsed, unverified, removedInvalid = [], stats }: Props) {
  const [open, setOpen] = useState<Set<number>>(new Set());
  const [showUnverified, setShowUnverified] = useState(false);
  const refs = useRef<Record<number, HTMLElement | null>>({});
  const valid = new Set(evidence.map((e) => e.citation_id));
  const { open: openPdf } = usePdfViewer();

  const toggle = (n: number) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(n)) next.delete(n);
      else next.add(n);
      return next;
    });

  const cite = (n: number) => {
    setOpen((prev) => new Set(prev).add(n));
    requestAnimationFrame(() => refs.current[n]?.scrollIntoView({ behavior: "smooth", block: "nearest" }));
  };

  const insufficient = status === "insufficient_evidence";

  return (
    <div className="answer-body">
      {insufficient ? (
        <div className="notice neutral">
          <strong>{text}</strong>
          <span>Try rephrasing the question, or check that the paper covers this topic.</span>
        </div>
      ) : (
        <CitedText text={text} valid={valid} onCite={cite} />
      )}

      {removedInvalid.length > 0 && (
        <div className="notice warn">
          <AlertTriangle size={16} />
          <span>
            The model cited {removedInvalid.map((n) => `[${n}]`).join(", ")}, which is not in the retrieved evidence.
            Those references were removed.
          </span>
        </div>
      )}

      {unverified.length > 0 && (
        <div className="notice warn">
          <AlertTriangle size={16} />
          <div>
            <span>
              {unverified.length} statement{unverified.length > 1 ? "s" : ""} could not be verified against the evidence.{" "}
            </span>
            <button className="link" onClick={() => setShowUnverified((v) => !v)}>
              {showUnverified ? "Hide" : "Show"}
            </button>
            {showUnverified && (
              <ul>
                {unverified.map((u, i) => (
                  <li key={i}>
                    “{u.text}” <em>{u.reason}</em>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      {evidence.length > 0 && (
        <section className="evidence" aria-label="Supporting evidence">
          <h4>{insufficient ? "Passages retrieved (not cited)" : "Supporting evidence"}</h4>
          {evidence.map((e) => {
            const isOpen = open.has(e.citation_id);
            const cited = citationsUsed.includes(e.citation_id);
            return (
              <article
                key={e.chunk_id}
                id={`${idPrefix}-ev-${e.citation_id}`}
                ref={(el) => { refs.current[e.citation_id] = el; }}
                className={"ev" + (isOpen ? " open" : "") + (cited ? "" : " uncited")}
              >
                <div
                  className="ev-head"
                  role="button"
                  tabIndex={0}
                  onClick={() => toggle(e.citation_id)}
                  onKeyDown={(ev) => {
                    if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); toggle(e.citation_id); }
                  }}
                  aria-expanded={isOpen}
                >
                  <span className="ev-num">{e.citation_id}</span>
                  <span className="ev-title">{e.title}</span>
                  <button
                    className="ev-page"
                    onClick={(ev) => { ev.stopPropagation(); openPdf(e.paper_id, e.title, e.page); }}
                    title="Open this page in the PDF"
                  >
                    Page {e.page}
                  </button>
                  <span className="ev-score" title="Cross-encoder relevance">{e.score.toFixed(2)}</span>
                  <ChevronDown size={16} className="chev" />
                </div>
                {isOpen && <blockquote className="ev-text">{e.text}</blockquote>}
              </article>
            );
          })}
          {stats && (
            <p className="stats">
              {stats.semantic_hits} semantic and {stats.bm25_hits} keyword matches fused into {stats.fused_candidates}{" "}
              candidates, reranked, {stats.selected} passage{stats.selected === 1 ? "" : "s"} kept.
            </p>
          )}
        </section>
      )}
    </div>
  );
}
