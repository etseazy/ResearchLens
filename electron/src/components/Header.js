import React from 'react';
import './Header.css';

function Header({ apiHealthy, paperCount }) {
  return (
    <header className="topbar">
      <div className="brand-lockup">
        <div className="brand-mark" aria-hidden="true">R</div>
        <div className="brand-copy">
          <div className="brand-name">ResearchLens</div>
          <div className="brand-subtitle">Scientific Literature Intelligence</div>
        </div>
      </div>

      <div className="topbar-meta">
        <div className={`connection-status ${apiHealthy ? 'connected' : 'disconnected'}`}>
          <span className="connection-dot" />
          <span>{apiHealthy ? 'Backend connected' : 'Backend disconnected'}</span>
        </div>
        <div className="topbar-divider" />
        <div className="indexed-count">
          <strong>{paperCount}</strong>
          <span>indexed {paperCount === 1 ? 'paper' : 'papers'}</span>
        </div>
      </div>
    </header>
  );
}

export default Header;
