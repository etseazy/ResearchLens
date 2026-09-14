import React, { useEffect, useRef, useState } from 'react';
import './App.css';
import AskTab from './tabs/AskTab';
import VerifyTab from './tabs/VerifyTab';
import CompareTab from './tabs/CompareTab';
import GraphTab from './tabs/GraphTab';
import GapsTab from './tabs/GapsTab';
import PapersTab from './tabs/PapersTab';
import Header from './components/Header';

const API_BASE = 'http://127.0.0.1:8000';

const tabs = [
  { id: 'ask', label: 'Ask', icon: '⌕', description: 'Question your literature' },
  { id: 'verify', label: 'Verify', icon: '✓', description: 'Check a research claim' },
  { id: 'compare', label: 'Compare', icon: '⇄', description: 'Contrast papers' },
  { id: 'graph', label: 'Graph', icon: '◇', description: 'Explore relationships' },
  { id: 'gaps', label: 'Gaps', icon: '◌', description: 'Find open problems' },
  { id: 'papers', label: 'Papers', icon: '▤', description: 'Manage your library' },
];

function App() {
  const [activeTab, setActiveTab] = useState('ask');
  const [apiHealthy, setApiHealthy] = useState(false);
  const [papers, setPapers] = useState([]);
  const [refreshCount, setRefreshCount] = useState(0);
  const [paperSearch, setPaperSearch] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState(null);
  const fileInputRef = useRef(null);

  useEffect(() => {
    checkApiHealth();
    loadPapers();
    const interval = setInterval(checkApiHealth, 5000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    loadPapers();
  }, [refreshCount]);

  const checkApiHealth = async () => {
    try {
      const response = await fetch(`${API_BASE}/health`);
      setApiHealthy(response.ok);
    } catch (err) {
      setApiHealthy(false);
    }
  };

  const loadPapers = async () => {
    try {
      const response = await fetch(`${API_BASE}/papers`);
      const data = await response.json();
      setPapers(Array.isArray(data.papers) ? data.papers : []);
    } catch (err) {
      console.error('Failed to load papers:', err);
    }
  };

  const refreshPapers = () => setRefreshCount((count) => count + 1);

  const handleSidebarUpload = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;

    setUploading(true);
    setUploadMessage(null);

    try {
      const formData = new FormData();
      formData.append('file', file);
      const response = await fetch(`${API_BASE}/papers/upload`, {
        method: 'POST',
        body: formData,
      });
      const data = await response.json();

      if (data.status === 'success') {
        setUploadMessage({ type: 'success', text: `${data.title || 'Paper'} added to the library.` });
        refreshPapers();
      } else {
        setUploadMessage({ type: 'error', text: data.message || 'Upload failed.' });
      }
    } catch (err) {
      setUploadMessage({ type: 'error', text: `Upload failed: ${err.message}` });
    } finally {
      setUploading(false);
      event.target.value = '';
    }
  };

  const filteredPapers = papers.filter((paper) =>
    (paper.title || '').toLowerCase().includes(paperSearch.toLowerCase())
  );

  const tabProps = {
    apiBase: API_BASE,
    papers,
    onPapersUpdated: refreshPapers,
  };

  return (
    <div className="app-shell">
      <Header apiHealthy={apiHealthy} paperCount={papers.length} />

      <div className="app-body">
        <aside className="sidebar">
          <div className="sidebar-section sidebar-library">
            <div className="sidebar-heading">
              <div>
                <span className="eyebrow">LIBRARY</span>
                <h2>Your papers</h2>
              </div>
              <span className="count-badge">{papers.length}</span>
            </div>

            <input
              ref={fileInputRef}
              className="visually-hidden"
              type="file"
              accept=".pdf"
              onChange={handleSidebarUpload}
            />
            <button
              className="upload-button"
              onClick={() => fileInputRef.current?.click()}
              disabled={uploading}
            >
              <span className="upload-icon">+</span>
              {uploading ? 'Indexing paper…' : 'Add paper'}
            </button>

            {uploadMessage && (
              <div className={`sidebar-message ${uploadMessage.type}`} role="status">
                {uploadMessage.text}
              </div>
            )}

            <div className="library-search-wrap">
              <span className="search-icon">⌕</span>
              <input
                value={paperSearch}
                onChange={(e) => setPaperSearch(e.target.value)}
                placeholder="Search library"
                aria-label="Search paper library"
              />
              {paperSearch && (
                <button className="clear-search" onClick={() => setPaperSearch('')} aria-label="Clear search">×</button>
              )}
            </div>

            <div className="paper-list-sidebar">
              {filteredPapers.length === 0 ? (
                <div className="sidebar-empty">
                  <div className="empty-glyph">⌁</div>
                  <p>{papers.length ? 'No matching papers' : 'Your library is empty'}</p>
                  <span>{papers.length ? 'Try another title.' : 'Add a PDF to begin exploring your literature.'}</span>
                </div>
              ) : (
                filteredPapers.map((paper) => (
                  <button
                    key={paper.paper_id}
                    className="paper-row"
                    onClick={() => setActiveTab('papers')}
                    title={paper.title}
                  >
                    <span className="paper-file-icon">PDF</span>
                    <span className="paper-row-copy">
                      <strong>{paper.title || 'Untitled paper'}</strong>
                      <small>{paper.chunk_count ?? '—'} chunks</small>
                    </span>
                  </button>
                ))
              )}
            </div>
          </div>

          <div className="sidebar-section sidebar-tools">
            <span className="eyebrow">WORKSPACE</span>
            <div className="tool-list">
              {tabs.map((tab) => (
                <button
                  key={tab.id}
                  className={`sidebar-tool ${activeTab === tab.id ? 'active' : ''}`}
                  onClick={() => setActiveTab(tab.id)}
                >
                  <span className="tool-icon">{tab.icon}</span>
                  <span>
                    <strong>{tab.label}</strong>
                    <small>{tab.description}</small>
                  </span>
                </button>
              ))}
            </div>
          </div>
        </aside>

        <main className="workspace">
          <div className="workspace-nav">
            <div className="tab-strip" role="tablist" aria-label="Research tools">
              {tabs.map((tab) => (
                <button
                  key={tab.id}
                  role="tab"
                  aria-selected={activeTab === tab.id}
                  className={`workspace-tab ${activeTab === tab.id ? 'active' : ''}`}
                  onClick={() => setActiveTab(tab.id)}
                >
                  <span>{tab.icon}</span>
                  {tab.label}
                </button>
              ))}
            </div>
            <div className="workspace-context">
              <span className={`context-dot ${apiHealthy ? 'online' : ''}`} />
              {apiHealthy ? 'Research engine ready' : 'Research engine unavailable'}
            </div>
          </div>

          <div className="workspace-content">
            {activeTab === 'ask' && <AskTab {...tabProps} />}
            {activeTab === 'verify' && <VerifyTab {...tabProps} />}
            {activeTab === 'compare' && <CompareTab {...tabProps} />}
            {activeTab === 'graph' && <GraphTab {...tabProps} />}
            {activeTab === 'gaps' && <GapsTab {...tabProps} />}
            {activeTab === 'papers' && <PapersTab {...tabProps} />}
          </div>
        </main>
      </div>
    </div>
  );
}

export default App;
