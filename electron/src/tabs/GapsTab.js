import React, { useState } from 'react';
import '../Tabs.css';

function GapsTab({ apiBase, papers }) {
  const [loading, setLoading] = useState(false);
  const [gaps, setGaps] = useState(null);
  const [error, setError] = useState(null);

  const handleAnalyze = async () => {
    setLoading(true); setError(null); setGaps(null);
    try {
      const response = await fetch(`${apiBase}/gaps`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) });
      const data = await response.json();
      if (data.status === 'success') setGaps(data.gaps); else setError(data.message || 'Analysis failed.');
    } catch (err) { setError(`Error connecting to server: ${err.message}`); }
    finally { setLoading(false); }
  };

  const renderGap = (gap, i) => (
    <div key={i} className="result-item gap-row">
      <span className="gap-number">{String(i + 1).padStart(2, '0')}</span>
      <p className="result-text">{typeof gap === 'string' ? gap : JSON.stringify(gap, null, 2)}</p>
    </div>
  );

  return (
    <div className="tab-container">
      <div className="tab-hero">
        <p className="tab-kicker">Research landscape</p>
        <h2>Find what the literature leaves open.</h2>
        <p className="tab-description">Analyze limitations and future-work signals across your indexed papers to surface potential research gaps.</p>
      </div>

      <div className="workspace-panel input-panel">
        <div className="input-actions">
          {papers.length === 0 ? <p className="warning">Add papers before running gap analysis.</p> : <p className="helper-text">Analysis will use the current indexed paper collection.</p>}
          <button onClick={handleAnalyze} disabled={loading || papers.length === 0} className="action-button">{loading ? <span className="loading-row"><span className="loading-spinner" />Analyzing…</span> : 'Analyze research gaps'}</button>
        </div>
      </div>

      {error && <div className="error-message" style={{ marginTop: 12 }}>{error}</div>}
      {gaps && <div className="result-section"><div className="result-heading"><h3>Potential gaps</h3><span className="result-meta">{Array.isArray(gaps) ? `${gaps.length} findings` : 'Analysis result'}</span></div>{Array.isArray(gaps) ? <div className="gaps-list">{gaps.map(renderGap)}</div> : <div className="result-item"><p className="result-text">{typeof gaps === 'string' ? gaps : JSON.stringify(gaps, null, 2)}</p></div>}</div>}
    </div>
  );
}

export default GapsTab;
