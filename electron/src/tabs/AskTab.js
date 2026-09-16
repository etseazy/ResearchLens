import React, { useState } from 'react';
import '../Tabs.css';

function AskTab({ apiBase, papers }) {
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [answer, setAnswer] = useState(null);
  const [error, setError] = useState(null);

  const handleAsk = async () => {
    if (!query.trim()) {
      setError('Please enter a research question.');
      return;
    }
    setLoading(true); setError(null); setAnswer(null);
    try {
      const response = await fetch(`${apiBase}/query/answer`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query }),
      });
      const data = await response.json();
      if (data.status === 'success') setAnswer(data);
      else setError(data.message || 'Failed to answer question.');
    } catch (err) { setError(`Error connecting to server: ${err.message}`); }
    finally { setLoading(false); }
  };

  return (
    <div className="tab-container">
      <div className="tab-hero">
        <p className="tab-kicker">Literature Q&A</p>
        <h2>Ask your research.</h2>
        <p className="tab-description">Ask a question across the indexed literature and inspect the evidence behind the answer.</p>
      </div>

      <div className="workspace-panel input-panel">
        <div className="input-section">
          <label className="field-label" htmlFor="research-question">
            Research question
            <span className="field-hint">{papers.length} {papers.length === 1 ? 'paper' : 'papers'} in scope</span>
          </label>
          <textarea id="research-question" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. What methods are most commonly used to detect…" className="query-input" disabled={loading} />
          <div className="input-actions">
            {papers.length === 0 ? <p className="warning">Add at least one paper before asking a question.</p> : <span />}
            <button onClick={handleAsk} disabled={loading || papers.length === 0} className="action-button">
              {loading ? <span className="loading-row"><span className="loading-spinner" />Thinking…</span> : 'Ask question'}
            </button>
          </div>
        </div>
      </div>

      {error && <div className="error-message" style={{ marginTop: 12 }}>{error}</div>}

      {answer && (
        <div className="result-section">
          <div className="result-answer">
            <div className="result-heading"><h3>Answer</h3><span className="result-meta">Generated from indexed literature</span></div>
            <p>{answer.answer}</p>
          </div>

          {answer.evidence && answer.evidence.length > 0 && (
            <div className="result-evidence">
              <div className="result-heading"><h3>Evidence</h3><span className="result-meta">{answer.evidence.length} retrieved {answer.evidence.length === 1 ? 'chunk' : 'chunks'}</span></div>
              <div className="evidence-list">
                {answer.evidence.map((e, i) => (
                  <div key={i} className="evidence-item">
                    <div className="evidence-header">
                      <div className="evidence-source">
                        <span className="evidence-paper">{e.paper_title || e.title || e.paper || 'Source paper'}</span>
                        <span className="evidence-location">{e.section || 'Source passage'}{e.page != null ? ` · Page ${e.page}` : ''}</span>
                      </div>
                      {typeof e.relevance === 'number' && <span className="evidence-relevance">{(e.relevance * 100).toFixed(0)}% match</span>}
                    </div>
                    <p className="evidence-text">{e.text || e.content || ''}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default AskTab;
