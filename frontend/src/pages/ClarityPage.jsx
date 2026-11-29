import { useState } from 'react'
import PageHeader from '../components/PageHeader.jsx'

const suggestedQuestions = [
  'What is the main contribution of this paper?',
  'How do these findings compare with earlier research?',
  'What open questions could I explore next?',
]

const capabilities = [
  'Understand research papers',
  'Explore complex concepts',
  'Compare research findings',
  'Discover research gaps',
]

function ClarityPage() {
  const [message, setMessage] = useState('')

  function chooseQuestion(question) {
    setMessage(question)
  }

  return (
    <section className="page-section clarity-page">
      <div className="clarity-intro">
        <div className="clarity-mark" aria-hidden="true">
          <svg viewBox="0 0 32 32" fill="none">
            <path d="m16 3 2.2 8.8L27 14l-8.8 2.2L16 25l-2.2-8.8L5 14l8.8-2.2L16 3Z" />
            <path d="m25 21 .9 3.1L29 25l-3.1.9L25 29l-.9-3.1L21 25l3.1-.9L25 21Z" />
          </svg>
        </div>
        <PageHeader
          eyebrow="Your AI Research Companion"
          title="Meet Clarity"
          description="Understand papers, explore complex ideas, compare findings, and uncover questions worth pursuing."
        />
      </div>

      <div className="clarity-capabilities" aria-label="What Clarity can help with">
        {capabilities.map((capability) => (
          <span className="clarity-capability" key={capability}>{capability}</span>
        ))}
      </div>

      <section className="clarity-conversation" aria-labelledby="clarity-start-title">
        <h2 id="clarity-start-title">Start with a question</h2>
        <p className="clarity-conversation-note">
          Choose an example to get started, or write your own below.
        </p>
        <div className="clarity-question-list">
          {suggestedQuestions.map((question) => (
            <button
              className="clarity-question"
              key={question}
              type="button"
              onClick={() => chooseQuestion(question)}
            >
              <span className="clarity-question-sparkle" aria-hidden="true">✦</span>
              {question}
            </button>
          ))}
        </div>

        <form className="clarity-compose" onSubmit={(event) => event.preventDefault()}>
          <label className="clarity-input-label" htmlFor="clarity-message">
            Your question
          </label>
          <textarea
            id="clarity-message"
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            placeholder="Ask about a paper, concept, or research direction..."
            rows="3"
          />
          <div className="clarity-compose-actions">
            {message && (
              <button className="clarity-clear" type="button" onClick={() => setMessage('')}>
                Clear
              </button>
            )}
            <button className="clarity-send" type="submit" disabled aria-disabled="true">
              Send <span aria-hidden="true">↑</span>
            </button>
          </div>
        </form>
        <p className="clarity-unavailable" role="status">
          AI responses aren’t available yet. Your question stays here and hasn’t been sent.
        </p>
      </section>
    </section>
  )
}

export default ClarityPage
