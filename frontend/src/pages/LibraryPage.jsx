import { useState } from 'react'
import PageHeader from '../components/PageHeader.jsx'

export const samplePapers = [
  {
    id: 1,
    title: 'Attention Is All You Need',
    authors: 'Ashish Vaswani, Noam Shazeer, Niki Parmar, et al.',
    year: 2017,
    category: 'Machine Learning',
    abstract: 'Illustrative sample: this paper presents a sequence modeling approach based on attention mechanisms.',
    methodology: 'Illustrative sample: encoder and decoder stacks use self-attention and feed-forward layers.',
    keyFindings: 'Illustrative sample: attention-based models can support effective sequence transduction.',
    limitations: 'Illustrative sample: training depends on substantial data and computing resources.',
  },
  {
    id: 2,
    title: 'Deep Residual Learning for Image Recognition',
    authors: 'Kaiming He, Xiangyu Zhang, Shaoqing Ren, Jian Sun',
    year: 2016,
    category: 'Computer Vision',
    abstract: 'Illustrative sample: this paper explores very deep residual networks for image recognition.',
    methodology: 'Illustrative sample: convolutional networks are trained with residual shortcut connections.',
    keyFindings: 'Illustrative sample: residual connections help train deeper image recognition models.',
    limitations: 'Illustrative sample: results depend on the datasets, task setup, and available compute.',
  },
  {
    id: 3,
    title: 'BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding',
    authors: 'Jacob Devlin, Ming-Wei Chang, Kenton Lee, Kristina Toutanova',
    year: 2019,
    category: 'Natural Language Processing',
    abstract: 'Illustrative sample: this paper studies language representations learned from bidirectional pre-training.',
    methodology: 'Illustrative sample: a Transformer encoder is pre-trained with masked language and sentence-pair tasks.',
    keyFindings: 'Illustrative sample: pre-trained representations can be adapted to a range of language tasks.',
    limitations: 'Illustrative sample: pre-training requires significant data and computational resources.',
  },
  {
    id: 4,
    title: 'A Survey on Bias and Fairness in Machine Learning',
    authors: 'Ninareh Mehrabi, Fred Morstatter, Nripsuta Saxena, et al.',
    year: 2021,
    category: 'AI Ethics',
    abstract: 'Illustrative sample: this survey organizes research on bias and fairness in machine learning.',
    methodology: 'Illustrative sample: prior literature is reviewed and grouped by sources of bias and mitigation approaches.',
    keyFindings: 'Illustrative sample: fairness definitions and evaluation choices vary across application contexts.',
    limitations: 'Illustrative sample: survey coverage and conclusions depend on the literature and scope selected.',
  },
  {
    id: 5,
    title: 'Scaling Laws for Neural Language Models',
    authors: 'Jared Kaplan, Sam McCandlish, Tom Henighan, et al.',
    year: 2020,
    category: 'Language Models',
    abstract: 'Illustrative sample: this paper examines how language model performance changes with scale.',
    methodology: 'Illustrative sample: empirical scaling relationships are analyzed across model sizes and training data.',
    keyFindings: 'Illustrative sample: model size, data, and compute are reported to relate to language model loss.',
    limitations: 'Illustrative sample: observed relationships may not generalize beyond the studied models and regimes.',
  },
]

function LibraryPage({ onSelectPaper }) {
  const [searchTerm, setSearchTerm] = useState('')
  const normalizedSearch = searchTerm.trim().toLowerCase()
  const filteredPapers = samplePapers.filter((paper) => {
    const searchableText = `${paper.title} ${paper.authors}`.toLowerCase()
    return searchableText.includes(normalizedSearch)
  })

  return (
    <section className="page-section">
      <PageHeader
        eyebrow="Your collection"
        title="My Library"
        description="A considered home for the papers that shape your research."
      />

      <div className="library-content">
        <label className="library-search-label" htmlFor="paper-search">
          Search papers
        </label>
        <input
          className="library-search"
          id="paper-search"
          type="search"
          placeholder="Search by title or author"
          value={searchTerm}
          onChange={(event) => setSearchTerm(event.target.value)}
        />

        {filteredPapers.length > 0 ? (
          <ul className="paper-list" aria-label="Research papers">
            {filteredPapers.map((paper) => (
              <li className="paper-row" key={paper.id}>
                <button
                  className="paper-row-button"
                  type="button"
                  onClick={() => onSelectPaper(paper)}
                >
                  <span className="paper-details">
                    <span className="paper-title">{paper.title}</span>
                    <span className="paper-authors">{paper.authors}</span>
                  </span>
                  <span className="paper-meta">
                    <span className="paper-year">{paper.year}</span>
                    <span className="paper-category">{paper.category}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <div className="library-empty" role="status">
            <h2>No papers found</h2>
            <p>Try a different title or author name.</p>
          </div>
        )}
      </div>
    </section>
  )
}

export default LibraryPage
