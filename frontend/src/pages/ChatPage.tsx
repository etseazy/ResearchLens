import { useEffect, useRef, useState } from "react";
import { Loader2, Send } from "lucide-react";
import { api } from "../services/api";
import { usePaperSelection } from "../services/hooks";
import WorkspaceHeader from "../components/WorkspaceHeader";
import AnswerBody from "../components/AnswerBody";
import ErrorNotice from "../components/ErrorNotice";
import type { ChatResponse } from "../types";

interface Turn {
  id: number;
  question: string;
  response?: ChatResponse;
  error?: string;
}

// Mirrors the six Paper Insights sections, phrased as questions, plus one open-ended prompt.
const SUGGESTIONS = [
  "What problem does this paper solve?",
  "What method do the authors propose?",
  "What are the key contributions?",
  "What datasets and metrics are used, and what were the results?",
  "What are the limitations of this work?",
];

export default function ChatPage() {
  const { papers, indexed, paper, select, error } = usePaperSelection("/chat");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);
  const textarea = useRef<HTMLTextAreaElement>(null);

  useEffect(() => { setTurns([]); }, [paper?.id]);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [turns.length, busy]);

  const ask = async (q: string) => {
    if (!paper || !q.trim() || busy) return;
    const id = Date.now();
    setTurns((t) => [...t, { id, question: q.trim() }]);
    setQuestion("");
    setBusy(true);
    try {
      const response = await api.chat(paper.id, q.trim());
      setTurns((t) => t.map((x) => (x.id === id ? { ...x, response } : x)));
    } catch (e) {
      setTurns((t) => t.map((x) => (x.id === id ? { ...x, error: (e as Error).message } : x)));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page chat">
      <header className="page-head"><h1>Chat with PDF</h1></header>
      {error && <ErrorNotice message={error} />}
      <WorkspaceHeader papers={papers} indexed={indexed} paper={paper} onSelect={select} />

      {paper && (
        <>
          <div className="thread">
            {turns.length === 0 && (
              <div className="suggestions">
                <p className="muted">Ask a question about this paper. Answers cite the exact page they come from.</p>
                {SUGGESTIONS.map((s) => (
                  <button key={s} className="chip" onClick={() => void ask(s)}>{s}</button>
                ))}
                <button
                  className="chip"
                  onClick={() => {
                    setQuestion("Explain ");
                    requestAnimationFrame(() => {
                      const el = textarea.current;
                      el?.focus();
                      el?.setSelectionRange(el.value.length, el.value.length);
                    });
                  }}
                >
                  Explain a technical term or concept…
                </button>
              </div>
            )}
            {turns.map((t) => (
              <div key={t.id} className="turn">
                <div className="question">{t.question}</div>
                <div className="card answer">
                  {!t.response && !t.error && (
                    <p className="muted"><Loader2 size={14} className="spin" /> Searching the paper and checking citations…</p>
                  )}
                  {t.error && <ErrorNotice message={t.error} />}
                  {t.response && (
                    <>
                      <h4>Answer</h4>
                      <AnswerBody
                        idPrefix={`t${t.id}`}
                        text={t.response.answer}
                        status={t.response.status}
                        evidence={t.response.evidence}
                        citationsUsed={t.response.citations_used}
                        unverified={t.response.unverified_statements}
                        removedInvalid={t.response.removed_invalid_citations}
                        stats={t.response.retrieval}
                      />
                    </>
                  )}
                </div>
              </div>
            ))}
            <div ref={bottom} />
          </div>

          <form className="composer" onSubmit={(e) => { e.preventDefault(); void ask(question); }}>
            <textarea
              ref={textarea}
              value={question}
              placeholder={`Ask about “${paper.title.slice(0, 60)}”`}
              rows={2}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void ask(question); }
              }}
            />
            <button className="btn primary" type="submit" disabled={busy || question.trim().length < 3}>
              <Send size={16} /> Ask
            </button>
          </form>
        </>
      )}
    </div>
  );
}
