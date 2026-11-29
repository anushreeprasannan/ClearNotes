import { useState } from 'react'
import PageHeader from '../components/PageHeader.jsx'

function OverviewPage({ activity, onNavigate, onContinueReading }) {
  const [showWelcome, setShowWelcome] = useState(true)
  const hasLastPaper = Boolean(activity.lastOpenedPaper)
  const hasLastSearch = Boolean(activity.lastAiSearch.trim())
  const isReturningVisitor = hasLastPaper || hasLastSearch

  return (
    <section className="page-section" id="overview">
      <PageHeader
        eyebrow="Your research workspace"
        title={isReturningVisitor ? 'Welcome back!' : 'Welcome to ClearNotes!'}
        description={
          isReturningVisitor
            ? 'Pick up where you left off, or explore something new.'
            : 'A thoughtful place to collect papers, follow ideas, and make connections across your research.'
        }
      />

      {isReturningVisitor ? (
        <div className="overview-activity" aria-label="Your recent activity">
          <section className="overview-activity-item">
            <h2>Last opened paper</h2>
            {hasLastPaper ? (
              <>
                <p>{activity.lastOpenedPaper.title || 'A paper from your library'}</p>
                <button className="text-action" type="button" onClick={onContinueReading}>
                  Continue Reading <span aria-hidden="true">→</span>
                </button>
              </>
            ) : (
              <>
                <p className="overview-prompt">Your next paper is waiting in My Library.</p>
                <button className="text-action" type="button" onClick={() => onNavigate('library')}>
                  Explore My Library <span aria-hidden="true">→</span>
                </button>
              </>
            )}
          </section>

          <section className="overview-activity-item">
            <h2>Last question for Clarity</h2>
            {hasLastSearch ? (
              <p className="overview-search-query">{activity.lastAiSearch}</p>
            ) : (
              <>
                <p className="overview-prompt">Clarity is ready when you want to explore a research question.</p>
                <button className="text-action" type="button" onClick={() => onNavigate('assistant')}>
                  Ask Clarity <span aria-hidden="true">→</span>
                </button>
              </>
            )}
          </section>
        </div>
      ) : (
        <div className="overview-start overview-first-visit">
          <div>
            <p className="section-kicker">A good place to begin</p>
            <p className="overview-prompt">
              Explore your library or meet Clarity, your research companion.
            </p>
          </div>
          <div className="overview-actions">
            <button className="primary-button" type="button" onClick={() => onNavigate('library')}>
              Explore My Library <span aria-hidden="true">→</span>
            </button>
            <button className="secondary-button" type="button" onClick={() => onNavigate('assistant')}>
              Meet Clarity
            </button>
          </div>
        </div>
      )}

      {!isReturningVisitor && (
        <p className="overview-footnote">Your work, organized at your pace.</p>
      )}

      {showWelcome && (
        <aside className="welcome-companion" aria-label="Welcome message">
          <svg className="welcome-book-icon" viewBox="0 0 40 40" fill="none" aria-hidden="true">
            <path d="M5 9.5c5.2-1.9 10.2-1.1 15 2.1v22c-4.8-3.2-9.8-4-15-2.1v-22Z" />
            <path d="M35 9.5c-5.2-1.9-10.2-1.1-15 2.1v22c4.8-3.2 9.8-4 15-2.1v-22Z" />
            <path d="M9 15c2.4-.4 4.5 0 6.5 1.1M9 20c2.4-.4 4.5 0 6.5 1.1M31 15c-2.4-.4-4.5 0-6.5 1.1M31 20c-2.4-.4-4.5 0-6.5 1.1" />
          </svg>
          <div className="welcome-copy">
            <p className="welcome-title">Welcome to your research space</p>
            <p>Every good idea starts with a page. Happy reading!</p>
          </div>
          <button
            className="welcome-close"
            type="button"
            aria-label="Dismiss welcome message"
            onClick={() => setShowWelcome(false)}
          >
            ×
          </button>
        </aside>
      )}
    </section>
  )
}

export default OverviewPage
