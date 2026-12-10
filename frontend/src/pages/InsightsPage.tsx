import { useCallback, useEffect, useState } from "react";
import { Loader2, RefreshCw } from "lucide-react";
import { api } from "../services/api";
import { usePaperSelection } from "../services/hooks";
import WorkspaceHeader from "../components/WorkspaceHeader";
import AnswerBody from "../components/AnswerBody";
import ErrorNotice from "../components/ErrorNotice";
import type { Insights } from "../types";

export default function InsightsPage() {
  const { papers, indexed, paper, select, error } = usePaperSelection("/insights");
  const [data, setData] = useState<Insights | null>(null);
  const [loading, setLoading] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  const load = useCallback(async (id: string, refresh: boolean) => {
    setLoading(true);
    setFailure(null);
    if (refresh) setData(null);
    try {
      setData(await api.insights(id, refresh));
    } catch (e) {
      setFailure((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setData(null);
    if (paper) void load(paper.id, false);
  }, [paper?.id, load]);

  return (
    <div className="page">
      <header className="page-head">
        <h1>Paper Insights</h1>
        {paper && (
          <button className="btn" disabled={loading} onClick={() => void load(paper.id, true)}>
            <RefreshCw size={15} className={loading ? "spin" : ""} /> Regenerate
          </button>
        )}
      </header>
      {error && <ErrorNotice message={error} />}
      <WorkspaceHeader papers={papers} indexed={indexed} paper={paper} onSelect={select} />

      {loading && !data && (
        <p className="muted"><Loader2 size={14} className="spin" /> Retrieving evidence and writing six sections. The first run for a paper takes a little while.</p>
      )}
      {failure && <ErrorNotice message={failure} />}

      <div className="insights">
        {data?.sections.map((s) => (
          <section key={s.key} className="card insight">
            <h3>{s.title}</h3>
            {s.status === "error" ? (
              <ErrorNotice title={`${s.title} could not be generated`} message={s.error ?? "Unknown error"} />
            ) : (
              <AnswerBody
                idPrefix={`in-${s.key}`}
                text={s.text}
                status={s.status}
                evidence={s.evidence}
                citationsUsed={s.citations_used}
                unverified={s.unverified_statements}
              />
            )}
          </section>
        ))}
      </div>
    </div>
  );
}
