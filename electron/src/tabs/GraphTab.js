import React, { useEffect, useState } from 'react';
import '../Tabs.css';

function GraphTab({ apiBase }) {
  const [entity, setEntity] = useState('');
  const [loading, setLoading] = useState(false);
  const [graph, setGraph] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => { loadGraph(); }, []);

  const loadGraph = async (entityFilter = '') => {
    setLoading(true); setError(null);
    try {
      const url = entityFilter ? `${apiBase}/graph?entity=${encodeURIComponent(entityFilter)}` : `${apiBase}/graph`;
      const response = await fetch(url);
      const data = await response.json();
      if (data.status === 'success') setGraph(data); else setError(data.message || 'Failed to load graph.');
    } catch (err) { setError(`Error connecting to server: ${err.message}`); }
    finally { setLoading(false); }
  };

  return (
    <div className="tab-container">
      <div className="tab-hero">
        <p className="tab-kicker">Knowledge graph</p>
        <h2>Explore concepts and relationships.</h2>
        <p className="tab-description">Search the graph by entity, then inspect the nodes and relationships returned by the backend.</p>
      </div>

      <div className="workspace-panel input-panel">
        <div className="input-actions">
          <input type="text" value={entity} onChange={(e) => setEntity(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && !loading && loadGraph(entity)} placeholder="Search for an entity (optional)…" className="text-input" disabled={loading} />
          <button onClick={() => loadGraph(entity)} disabled={loading} className="action-button">{loading ? 'Loading…' : 'Search graph'}</button>
        </div>
      </div>

      {error && <div className="error-message" style={{ marginTop: 12 }}>{error}</div>}

      {graph && (
        <div className="result-section">
          <div className="graph-grid">
            <div className="graph-info">
              <div className="result-heading"><h3>Entities</h3><span className="result-meta">{graph.nodes?.length || 0} nodes</span></div>
              {graph.nodes?.length ? <div className="node-list">{graph.nodes.map((node, i) => <span key={i} className="node-badge">{node.label || node.name || JSON.stringify(node)}</span>)}</div> : <p className="empty-message" style={{ marginTop: 10 }}>No entities returned.</p>}
            </div>
            <div className="graph-info">
              <div className="result-heading"><h3>Relationships</h3><span className="result-meta">{graph.edges?.length || 0} edges</span></div>
              {graph.edges?.length ? <div className="edge-list">{graph.edges.map((edge, i) => <div key={i} className="edge-item"><span className="edge-from">{edge.from || edge.source}</span><span className="edge-relation">→</span><span className="edge-to">{edge.to || edge.target}</span></div>)}</div> : <p className="empty-message" style={{ marginTop: 10 }}>No relationships returned.</p>}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default GraphTab;
