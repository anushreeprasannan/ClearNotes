import { apiRequest } from './client.js'

let initializationPromise

export function initializeGuestSession() {
  if (!initializationPromise) {
    initializationPromise = apiRequest('/api/guest-session', { method: 'POST' })
      .catch((error) => {
        initializationPromise = null
        throw error
      })
  }

  return initializationPromise
}
