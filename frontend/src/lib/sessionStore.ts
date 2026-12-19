/**
 * Keeps a study session's progress in this browser tab, so a refresh picks up
 * where you were instead of starting over. Each session's address is its key.
 * It lasts for the day only: the server forgets questions after a few days, and
 * today's review is only today's.
 */

type Stored<T> = { day: string; state: T }

const PREFIX = 'stet:session:'

function today() {
  return new Date().toLocaleDateString('en-CA')
}

export function loadSession<T>(key: string): T | null {
  try {
    const raw = sessionStorage.getItem(PREFIX + key)
    if (!raw) return null
    const stored = JSON.parse(raw) as Stored<T>
    if (stored.day !== today()) {
      sessionStorage.removeItem(PREFIX + key)
      return null
    }
    return stored.state
  } catch {
    return null
  }
}

export function saveSession<T>(key: string, state: T) {
  try {
    sessionStorage.setItem(PREFIX + key, JSON.stringify({ day: today(), state } satisfies Stored<T>))
  } catch {
    // Storage full or blocked: a refresh starts over, as before.
  }
}

export function clearSession(key: string) {
  try {
    sessionStorage.removeItem(PREFIX + key)
  } catch {
    // Nothing to clear.
  }
}
