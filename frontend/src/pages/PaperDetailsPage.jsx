import PageHeader from '../components/PageHeader.jsx'

const sectionIcons = {
  abstract: (
    <>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <path d="M14 2v6h6M8 13h8M8 17h8" />
    </>
  ),
  methodology: (
    <>
      <path d="M9 3h6M10 3v6l-5.2 8.2A3.2 3.2 0 0 0 7.5 22h9a3.2 3.2 0 0 0 2.7-4.8L14 9V3" />
      <path d="M7.5 16h9" />
    </>
  ),
  findings: (
    <>
      <path d="M9 18h6M10 22h4M8.2 14.5A7 7 0 1 1 15.8 14.5c-1 .8-1.3 1.5-1.3 3.5h-5c0-2-.3-2.7-1.3-3.5Z" />
    </>
  ),
  limitations: (
    <>
      <circle cx="12" cy="12" r="10" />
      <path d="M12 8v5M12 16h.01" />
    </>
  ),
}

const sections = [
  { id: 'abstract', title: 'Abstract', icon: sectionIcons.abstract, contentKey: 'abstract' },
  { id: 'methodology', title: 'Methodology', icon: sectionIcons.methodology, contentKey: 'methodology' },
  { id: 'findings', title: 'Key Findings', icon: sectionIcons.findings, contentKey: 'keyFindings' },
  { id: 'limitations', title: 'Limitations', icon: sectionIcons.limitations, contentKey: 'limitations' },
]

function PaperDetailsPage({ paper, onBack }) {
  return (
    <section className="page-section paper-details-page">
      <button className="back-button" type="button" onClick={onBack}>
        <span aria-hidden="true">←</span> Back to My Library
      </button>

      <PageHeader
        eyebrow={paper.category}
        title={paper.title}
        description={`${paper.authors} · ${paper.year}`}
      />

      <div className="paper-content-sections">
        {sections.map((section, index) => (
          <section className="paper-content-section" key={section.id}>
            <h2 className="paper-section-heading">
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                {section.icon}
              </svg>
              {section.title}
            </h2>
            <p>{paper[section.contentKey]}</p>
            {index < sections.length - 1 && <div className="paper-section-divider" />}
          </section>
        ))}
      </div>
    </section>
  )
}

export default PaperDetailsPage
