import { useRef, useState } from 'react'
import researchDeskImage from '../assets/clearnotes-research-desk.png'
import { initializeGuestSession } from '../api/guestSession.js'

function WelcomePage({ onContinue }) {
  const [isStarting, setIsStarting] = useState(false)
  const [message, setMessage] = useState(null)
  const requestInProgress = useRef(false)

  async function continueAsGuest() {
    if (requestInProgress.current) return

    requestInProgress.current = true
    setIsStarting(true)
    setMessage(null)

    try {
      await initializeGuestSession()
    } catch {
      requestInProgress.current = false
      setIsStarting(false)
      setMessage({
        type: 'error',
        text: 'We couldn’t start your guest session right now. Please try again.',
      })
      return
    }

    requestInProgress.current = false
    setIsStarting(false)
    onContinue()
  }

  function showComingSoon(feature) {
    setMessage({
      type: 'notice',
      text: `${feature} is coming soon.`,
    })
  }

  return (
    <main className="welcome-page">
      <section className="welcome-panel" aria-labelledby="welcome-title">
        <div className="welcome-content">
          <div className="welcome-brand" aria-label="ClearNotes">
            <span className="welcome-monogram" aria-hidden="true">C</span>
            <span className="welcome-brand-name">ClearNotes</span>
          </div>

          <p className="welcome-eyebrow">Your AI Research Companion</p>
          <h1 id="welcome-title">Research, with greater clarity.</h1>
          <p className="welcome-description">
            A smarter way to read, understand and explore research.
          </p>

          <div className="welcome-actions">
            <button
              className="welcome-signin-button"
              type="button"
              onClick={() => showComingSoon('Sign in')}
            >
              Sign In
            </button>
            <button
              className="welcome-guest-button"
              type="button"
              onClick={continueAsGuest}
              disabled={isStarting}
              aria-busy={isStarting}
            >
              {isStarting ? 'Starting your workspace…' : 'Continue as Guest'}
            </button>
          </div>

          <p className="welcome-signup">
            New to ClearNotes?{' '}
            <button
              className="welcome-signup-link"
              type="button"
              onClick={() => showComingSoon('Sign up')}
            >
              Sign Up
            </button>
          </p>

          <p className="welcome-expiry-notice">
            Guest sessions expire after 30 days. Save any important research before your session expires. Account registration is coming soon.
          </p>

          <p className="welcome-message" role="status" aria-live="polite">
            {message && (
              <span className={`welcome-message-${message.type}`}>{message.text}</span>
            )}
          </p>
        </div>
      </section>

      <div className="welcome-image-panel">
        <img
          className="welcome-research-image"
          src={researchDeskImage}
          alt="Research desk covered with papers, handwritten notes, glasses and pens"
        />
      </div>
    </main>
  )
}

export default WelcomePage
