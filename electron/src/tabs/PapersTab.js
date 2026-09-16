import React, { useState } from 'react';
import '../Tabs.css';

function PapersTab({ apiBase, papers, onPapersUpdated }) {
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);

  const handleFileSelect = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true); setError(null); setSuccess(null);
    try {
      const formData = new FormData();
      formData.append('file', file);
      const response = await fetch(`${apiBase}/papers/upload`, { method: 'POST', body: formData });
      const data = await response.json();
      if (data.status === 'success') {
        setSuccess(`“${data.title || 'Paper'}” was added successfully${data.chunks != null ? ` · ${data.chunks} chunks` : ''}.`);
        onPapersUpdated();
      } else setError(data.message || 'Upload failed.');
    } catch (err) { setError(`Upload failed: ${err.message}`); }
    finally { setUploading(false); event.target.value = ''; }
  };

  return (
    <div className="tab-container">
      <div className="tab-hero">
        <p className="tab-kicker">Paper library</p>
        <h2>Manage your research collection.</h2>
        <p className="tab-description">Indexed PDFs become the evidence base for questions, verification, comparisons, graph exploration, and gap analysis.</p>
      </div>

      <div className="papers-toolbar">
        <div className="papers-toolbar-copy"><strong>{papers.length} indexed {papers.length === 1 ? 'paper' : 'papers'}</strong><span>PDFs currently available to the ResearchLens engine</span></div>
        <label>
          <input id="pdf-input" type="file" accept=".pdf" onChange={handleFileSelect} disabled={uploading} className="visually-hidden" />
          <span className="action-button" style={{ display: 'inline-flex', alignItems: 'center', cursor: uploading ? 'wait' : 'pointer' }}>{uploading ? 'Indexing…' : 'Add PDF'}</span>
        </label>
      </div>

      {error && <div className="error-message" style={{ marginTop: 10 }}>{error}</div>}
      {success && <div className="success-message" style={{ marginTop: 10 }}>{success}</div>}

      <div className="result-section">
        {papers.length === 0 ? <div className="empty-message">No papers indexed yet. Upload a PDF to build your research library.</div> : (
          <div className="papers-grid">
            {papers.map((paper) => (
              <article key={paper.paper_id} className="paper-card">
                <div className="paper-card-top"><h4>{paper.title || 'Untitled paper'}</h4><span className="paper-card-id">{paper.paper_id.substring(0, 10)}…</span></div>
                <div className="paper-detail-row"><span>Indexed chunks</span><strong>{paper.chunk_count ?? '—'}</strong></div>
              </article>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export default PapersTab;
