import { useCallback, useEffect, useState } from "react";
import { Check, Copy } from "lucide-react";
import { api } from "../services/api";
import { usePaperSelection } from "../services/hooks";
import WorkspaceHeader from "../components/WorkspaceHeader";
import ErrorNotice from "../components/ErrorNotice";
import type { Citations, Paper } from "../types";

const STYLES = [
  { key: "ieee", label: "IEEE" },
  { key: "apa", label: "APA" },
  { key: "mla", label: "MLA" },
] as const;

function MetadataForm({ paper, onSaved }: { paper: Paper; onSaved: () => void }) {
  const [title, setTitle] = useState(paper.title);
  const [authors, setAuthors] = useState(paper.authors.join("\n"));
  const [year, setYear] = useState(paper.year ?? "");
  const [venue, setVenue] = useState(paper.venue ?? "");
  const [doi, setDoi] = useState(paper.doi ?? "");
  const [arxivId, setArxivId] = useState(paper.arxiv_id ?? "");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const save = async () => {
    setSaving(true);
    setErr(null);
    try {
      await api.updatePaper(paper.id, {
        title,
        authors: authors.split("\n").map((a) => a.trim()).filter(Boolean),
        year: year.trim() || null,
        venue: venue.trim() || null,
        doi: doi.trim() || null,
        arxiv_id: arxivId.trim() || null,
      });
      onSaved();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="form">
      <label>Title<input value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      <label>Authors (one per line)<textarea rows={3} value={authors} onChange={(e) => setAuthors(e.target.value)} /></label>
      <div className="form-row">
        <label>Year<input value={year} onChange={(e) => setYear(e.target.value)} /></label>
        <label>Journal or conference<input value={venue} onChange={(e) => setVenue(e.target.value)} /></label>
        <label>DOI<input value={doi} onChange={(e) => setDoi(e.target.value)} /></label>
      </div>
      <label>arXiv ID (if a preprint, e.g. 2301.00001)<input value={arxivId} onChange={(e) => setArxivId(e.target.value)} /></label>
      {err && <ErrorNotice message={err} />}
      <button className="btn primary" disabled={saving} onClick={() => void save()}>Save details</button>
    </div>
  );
}

export default function CitationsPage() {
  const { papers, indexed, paper, select, error, refresh } = usePaperSelection("/citations");
  const [data, setData] = useState<Citations | null>(null);
  const [style, setStyle] = useState<(typeof STYLES)[number]["key"]>("ieee");
  const [copied, setCopied] = useState(false);
  const [editing, setEditing] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  const load = useCallback(async (id: string) => {
    try {
      setData(await api.citations(id));
      setFailure(null);
    } catch (e) {
      setFailure((e as Error).message);
    }
  }, []);

  useEffect(() => {
    setData(null);
    setEditing(false);
    if (paper) void load(paper.id);
  }, [paper?.id, load]);

  const copy = async () => {
    if (!data) return;
    await navigator.clipboard.writeText(data[style]);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="page narrow">
      <header className="page-head"><h1>Citation Generator</h1></header>
      {error && <ErrorNotice message={error} />}
      <WorkspaceHeader papers={papers} indexed={indexed} paper={paper} onSelect={select} />
      {failure && <ErrorNotice message={failure} />}

      {paper && data && (
        <>
          <div className="tabs" role="tablist">
            {STYLES.map((s) => (
              <button key={s.key} role="tab" aria-selected={style === s.key} className={"tab" + (style === s.key ? " active" : "")} onClick={() => setStyle(s.key)}>
                {s.label}
              </button>
            ))}
          </div>
          <div className="card citation">
            <p className="citation-text">{data[style]}</p>
            <button className="btn small" onClick={() => void copy()}>
              {copied ? <Check size={14} /> : <Copy size={14} />} {copied ? "Copied" : "Copy"}
            </button>
          </div>
          {data.missing_fields.length > 0 && (
            <div className="notice warn">
              <span>
                Not found in the paper: {data.missing_fields.join(", ")}. These are marked as unavailable rather than guessed.
                Add them below if you know them.
              </span>
            </div>
          )}
          <button className="link" onClick={() => setEditing((v) => !v)}>
            {editing ? "Hide details" : "Edit paper details"}
          </button>
          {editing && (
            <MetadataForm key={paper.id} paper={paper} onSaved={() => { void refresh(); void load(paper.id); }} />
          )}
        </>
      )}
    </div>
  );
}
