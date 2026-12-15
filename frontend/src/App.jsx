import { useState } from 'react'
import AppShell from './components/AppShell.jsx'
import Sidebar from './components/Sidebar.jsx'
import PageHeader from './components/PageHeader.jsx'
import OverviewPage from './pages/OverviewPage.jsx'
import LibraryPage, { samplePapers } from './pages/LibraryPage.jsx'
import PaperDetailsPage from './pages/PaperDetailsPage.jsx'
import ClarityPage from './pages/ClarityPage.jsx'
import WelcomePage from './pages/WelcomePage.jsx'
import './styles/tokens.css'
import './styles/global.css'
import './styles/layout.css'
import './styles/components.css'
import './styles/welcome.css'

const pages = [
  { id: 'overview', label: 'Overview' },
  { id: 'library', label: 'My Library' },
  { id: 'assistant', label: 'Clarity' },
  { id: 'compare', label: 'Compare Papers' },
  { id: 'insights', label: 'Research Insights' },
]

const GUEST_ACTIVITY_KEY = 'clearnotes-guest-activity'

function readGuestActivity() {
  try {
    const savedActivity = localStorage.getItem(GUEST_ACTIVITY_KEY)
    if (!savedActivity) return { lastOpenedPaper: null, lastAiSearch: '' }

    const parsedActivity = JSON.parse(savedActivity)
    const savedPaper = parsedActivity?.lastOpenedPaper
    return {
      lastOpenedPaper:
        savedPaper && (typeof savedPaper.id === 'number' || typeof savedPaper.id === 'string')
          ? savedPaper
          : null,
      lastAiSearch: typeof parsedActivity?.lastAiSearch === 'string'
        ? parsedActivity.lastAiSearch
        : '',
    }
  } catch {
    return { lastOpenedPaper: null, lastAiSearch: '' }
  }
}

function App() {
  const [hasEnteredWorkspace, setHasEnteredWorkspace] = useState(false)
  const [activePage, setActivePage] = useState('overview')
  const [selectedPaper, setSelectedPaper] = useState(null)
  const [guestActivity, setGuestActivity] = useState(readGuestActivity)
  const selectedPage = pages.find((page) => page.id === activePage)

  function updateGuestActivity(updates) {
    const nextActivity = { ...guestActivity, ...updates }
    setGuestActivity(nextActivity)
    try {
      localStorage.setItem(GUEST_ACTIVITY_KEY, JSON.stringify(nextActivity))
    } catch {
      // Keep the activity in React state for this session if storage is unavailable.
    }
  }

  function selectPaper(paper) {
    setSelectedPaper(paper)
    setActivePage('library')
    updateGuestActivity({ lastOpenedPaper: { id: paper.id, title: paper.title } })
  }

  function continueReading() {
    const savedId = guestActivity.lastOpenedPaper?.id
    const paper = samplePapers.find((item) => item.id === savedId)
    setSelectedPaper(paper || null)
    setActivePage('library')
  }

  if (!hasEnteredWorkspace) {
    return <WelcomePage onContinue={() => setHasEnteredWorkspace(true)} />
  }

  return (
    <AppShell>
      <Sidebar
        pages={pages}
        activePage={activePage}
        onNavigate={(page) => {
          setSelectedPaper(null)
          setActivePage(page)
        }}
      />
      <main className="main-content">
        {activePage === 'overview' ? (
          <OverviewPage
            activity={guestActivity}
            onNavigate={setActivePage}
            onContinueReading={continueReading}
            onSaveAiSearch={(query) => updateGuestActivity({ lastAiSearch: query })}
          />
        ) : activePage === 'library' && selectedPaper ? (
          <PaperDetailsPage
            paper={selectedPaper}
            onBack={() => setSelectedPaper(null)}
          />
        ) : activePage === 'library' ? (
          <LibraryPage onSelectPaper={selectPaper} />
        ) : activePage === 'assistant' ? (
          <ClarityPage />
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
