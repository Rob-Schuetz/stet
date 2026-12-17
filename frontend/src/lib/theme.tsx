import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'

type ThemeContextValue = {
  dark: boolean
  setDark: (dark: boolean) => void
  accent: string
  setAccent: (accent: string) => void
}

export const ACCENTS = [
  { name: 'Blue', value: '#2563eb' },
  { name: 'Violet', value: '#7c3aed' },
  { name: 'Teal', value: '#0f766e' },
  { name: 'Red', value: '#dc2626' },
  { name: 'Orange', value: '#c2410c' },
  { name: 'Green', value: '#15803d' },
]

const THEME_KEY = 'stet-theme'
const ACCENT_KEY = 'stet-accent'
const ThemeContext = createContext<ThemeContextValue | null>(null)

function load(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null // private mode
  }
}

function save(key: string, value: string) {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* private mode */
  }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  // Follow the device until a theme is chosen here.
  const [dark, setDark] = useState(() => {
    const saved = load(THEME_KEY)
    return saved ? saved === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches
  })
  const [accent, setAccent] = useState(() => load(ACCENT_KEY) ?? ACCENTS[0].value)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
    document.documentElement.style.colorScheme = dark ? 'dark' : 'light'
  }, [dark])

  useEffect(() => {
    document.documentElement.style.setProperty('--c-accent', accent)
  }, [accent])

  const value = {
    dark,
    setDark: (next: boolean) => {
      setDark(next)
      save(THEME_KEY, next ? 'dark' : 'light')
    },
    accent,
    setAccent: (next: string) => {
      setAccent(next)
      save(ACCENT_KEY, next)
    },
  }
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}

export function useTheme(): ThemeContextValue {
  const value = useContext(ThemeContext)
  if (!value) throw new Error('useTheme must be used within ThemeProvider')
  return value
}
