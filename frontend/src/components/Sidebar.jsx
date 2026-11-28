function Sidebar({ pages, activePage, onNavigate }) {
  return (
    <aside className="sidebar">
      <a className="brand" href="#overview" onClick={() => onNavigate('overview')}>
        <span className="brand-mark" aria-hidden="true" />
        <span className="brand-name">ClearNotes</span>
      </a>

      <p className="sidebar-label">Workspace</p>
      <nav className="primary-navigation" aria-label="Main navigation">
        {pages.map((page) => (
          <button
            className={`navigation-link${activePage === page.id ? ' is-active' : ''}`}
            key={page.id}
            type="button"
            aria-current={activePage === page.id ? 'page' : undefined}
            onClick={() => onNavigate(page.id)}
          >
            <span className={`navigation-mark mark-${page.id}`} aria-hidden="true" />
            <span>{page.label}</span>
          </button>
        ))}
      </nav>

      <div className="sidebar-footer">
        <span className="status-dot" aria-hidden="true" />
        A quiet space for research
      </div>
    </aside>
  )
}

export default Sidebar
