import { useState } from 'react'
import AppShell from './components/AppShell.jsx'
import Sidebar from './components/Sidebar.jsx'
import PageHeader from './components/PageHeader.jsx'
import OverviewPage from './pages/OverviewPage.jsx'
import './styles/tokens.css'
import './styles/global.css'
import './styles/layout.css'
import './styles/components.css'

const pages = [
  { id: 'overview', label: 'Overview' },
  { id: 'library', label: 'My Library' },
  { id: 'assistant', label: 'AI Assistant' },
  { id: 'compare', label: 'Compare Papers' },
  { id: 'insights', label: 'Research Insights' },
]

function App() {
  const [activePage, setActivePage] = useState('overview')
  const selectedPage = pages.find((page) => page.id === activePage)

  return (
    <AppShell>
      <Sidebar
        pages={pages}
        activePage={activePage}
        onNavigate={setActivePage}
      />
      <main className="main-content">
        {activePage === 'overview' ? (
          <OverviewPage onNavigate={setActivePage} />
        ) : (
          <section className="page-section" aria-live="polite">
            <PageHeader
              eyebrow="Research workspace"
              title={selectedPage.label}
              description="This area is ready for the next part of your research workflow."
            />
            <p className="placeholder-note">
              {selectedPage.label} tools will appear here.
            </p>
          </section>
        )}
      </main>
    </AppShell>
  )
}

export default App
