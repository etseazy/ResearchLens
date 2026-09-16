import React, { useState } from 'react';
import '../Tabs.css';

function VerifyTab({ apiBase, papers }) {
  const [claim, setClaim] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  const handleVerify = async () => {
    if (!claim.trim()) { setError('Please enter a claim to verify.'); return; }
    setLoading(true); setError(null); setResult(null);
    try {
      const response = await fetch(`${apiBase}/query/verify`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ claim }) });
      const data = await response.json();
      if (data.status === 'success') setResult(data); else setError(data.message || 'Verification failed.');
    } catch (err) { setError(`Error connecting to server: ${err.message}`); }
    finally { setLoading(false); }
  };

  const verdictClass = (verdict) => {
    if (verdict === 'SUPPORTED') return 'verdict-supported';
    if (verdict === 'CONTRADICTED') return 'verdict-contradicted';
    if (verdict === 'NOT_FOUND') return 'verdict-not-found';
    return '';
  };

  return (
    <div className="tab-container">
      <div className="tab-hero">
        <p className="tab-kicker">Claim verification</p>
        <h2>Test a claim against the literature.</h2>
        <p className="tab-description">See whether the indexed papers support, contradict, or fail to substantiate a specific statement.</p>
      </div>

      <div className="workspace-panel input-panel">
        <div className="input-section">
          <label className="field-label" htmlFor="claim-input">Claim to verify</label>
          <textarea id="claim-input" value={claim} onChange={(e) => setClaim(e.target.value)} placeholder="Enter a precise research claim…" className="query-input" disabled={loading} />
          <div className="input-actions">
            {papers.length === 0 ? <p className="warning">Add papers to enable verification.</p> : <span />}
            <button onClick={handleVerify} disabled={loading || papers.length === 0} className="action-button">
              {loading ? <span className="loading-row"><span className="loading-spinner" />Checking…</span> : 'Verify claim'}
            </button>
          </div>
        </div>
      </div>

      {error && <div className="error-message" style={{ marginTop: 12 }}>{error}</div>}

      {result && (
        <div className="result-section">
          <div className="result-answer verdict-panel">
            <div className="verdict-copy">
              <h3>Verification result</h3>
              <p>Confidence {typeof result.confidence === 'number' ? `${(result.confidence * 100).toFixed(0)}%` : 'not provided'}</p>
            </div>
            <span className={`verdict-badge ${verdictClass(result.verdict)}`}>{result.verdict || 'UNKNOWN'}</span>
          </div>

          {result.supporting_evidence?.length > 0 && (
            <div className="result-evidence">
              <div className="result-heading"><h3>Supporting evidence</h3><span className="result-meta">{result.supporting_evidence.length} passages</span></div>
              <div className="evidence-list">
                {result.supporting_evidence.map((e, i) => <div key={i} className="evidence-item"><p className="evidence-text">{typeof e === 'string' ? e : JSON.stringify(e)}</p></div>)}
              </div>
            </div>
          )}

          {result.contradicting_evidence?.length > 0 && (
            <div className="result-evidence">
              <div className="result-heading"><h3>Contradicting evidence</h3><span className="result-meta">{result.contradicting_evidence.length} passages</span></div>
              <div className="evidence-list">
                {result.contradicting_evidence.map((e, i) => <div key={i} className="evidence-item" style={{ borderLeftColor: '#b24d45' }}><p className="evidence-text">{typeof e === 'string' ? e : JSON.stringify(e)}</p></div>)}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default VerifyTab;
