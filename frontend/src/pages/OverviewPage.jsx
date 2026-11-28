import PageHeader from '../components/PageHeader.jsx'

function OverviewPage({ onNavigate }) {
  return (
    <section className="page-section" id="overview">
      <PageHeader
        eyebrow="Your research workspace"
        title="Make room for your next discovery."
        description="A thoughtful place to collect papers, follow ideas, and make connections across your research."
      />

      <div className="overview-start">
        <div>
          <p className="section-kicker">Start with your library</p>
          <p className="overview-prompt">
            Bring your reading together and return to it whenever you are ready.
          </p>
        </div>
        <button
          className="primary-button"
          type="button"
          onClick={() => onNavigate('library')}
        >
          Open My Library
          <span aria-hidden="true">→</span>
        </button>
      </div>

      <p className="overview-footnote">
        Your work, organized at your pace.
      </p>
    </section>
  )
}

export default OverviewPage
