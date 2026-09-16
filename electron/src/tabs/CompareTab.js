import React, { useState } from 'react';
import '../Tabs.css';

function CompareTab({ apiBase, papers }) {
  const [selectedPapers, setSelectedPapers] = useState([]);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  const togglePaper = (paperId) => setSelectedPapers((prev) => prev.includes(paperId) ? prev.filter((id) => id !== paperId) : [...prev, paperId]);

  const handleCompare = async () => {
    if (selectedPapers.length < 2) { setError('Select at least two papers to compare.'); return; }
    setLoading(true); setError(null); setResult(null);
    try {
      const response = await fetch(`${apiBase}/compare`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ paper_ids: selectedPapers, dimensions: ['Method', 'Results', 'Limitations'] }) });
      const data = await response.json();
      if (data.status === 'success') setResult(data); else setError(data.message || 'Comparison failed.');
    } catch (err) { setError(`Error connecting to server: ${err.message}`); }
    finally { setLoading(false); }
  };

  return (
    <div className="tab-container">
      <div className="tab-hero">
        <p className="tab-kicker">Cross-paper analysis</p>
        <h2>Compare studies side by side.</h2>
        <p className="tab-description">Select papers from your library and compare the dimensions already supported by the ResearchLens backend.</p>
      </div>

      <div className="workspace-panel input-panel">
        <div className="input-section">
          <div className="field-label"><span>Select papers</span><span className="selection-count">{selectedPapers.length} selected · minimum 2</span></div>
          {papers.length === 0 ? <p className="empty-message">No papers indexed yet. Add papers from the library sidebar.</p> : (
            <div className="paper-selector">
              <div className="paper-list">
                {papers.map((paper) => (
                  <label key={paper.paper_id} className={`paper-item ${selectedPapers.includes(paper.paper_id) ? 'selected' : ''}`}>
                    <input type="checkbox" checked={selectedPapers.includes(paper.paper_id)} onChange={() => togglePaper(paper.paper_id)} />
                    <div className="paper-info"><p className="paper-title">{paper.title}</p><p className="paper-chunks">{paper.chunk_count} chunks · {paper.paper_id.substring(0, 12)}…</p></div>
                  </label>
                ))}
              </div>
              <div className="input-actions"><span /><button onClick={handleCompare} disabled={loading || selectedPapers.length < 2} className="action-button">{loading ? <span className="loading-row"><span className="loading-spinner" />Comparing…</span> : 'Compare selected'}</button></div>
            </div>
          )}
        </div>
      </div>

      {error && <div className="error-message" style={{ marginTop: 12 }}>{error}</div>}

      {result && (
        <div className="result-section">
          <div className="result-heading"><h3>Comparison</h3><span className="result-meta">{selectedPapers.length} papers selected</span></div>
          {typeof result.comparison === 'string' ? <div className="result-item"><p className="result-text">{result.comparison}</p></div> : Object.entries(result.comparison || {}).map(([dimension, content]) => <div key={dimension} className="result-item"><p className="result-title">{dimension}</p><p className="result-text">{typeof content === 'string' ? content : JSON.stringify(content, null, 2)}</p></div>)}
        </div>
      )}
    </div>
  );
}

export default CompareTab;
