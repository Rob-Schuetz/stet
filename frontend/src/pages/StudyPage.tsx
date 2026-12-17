import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, buttonClass, Card, Field, Input, Select } from '@/components/shared/ui'
import { useDecks, useHealth, useSaveSettings, useStudySettings } from '@/lib/queries'
import { count } from '@/lib/utils'
import type { StudyMode } from '@/types'

const QUICK_PICKS = [10, 25, 50, 100]
const PAIR_CHOICES = [4, 5, 6, 7, 8, 9, 10]

const MODES: { value: StudyMode; label: string }[] = [
  { value: 'mixed', label: 'Mixed, like the daily review' },
  { value: 'choose_meaning', label: 'Pick the meaning' },
  { value: 'choose_word', label: 'Pick the word' },
  { value: 'type_word', label: 'Type the word' },
  { value: 'choose_synonym', label: 'Pick the synonyms' },
  { value: 'match', label: 'Match words and meanings' },
]

/** Your last choices, kept in this browser. */
function remembered(key: string, fallback: string): string {
  try {
    return localStorage.getItem(`stet-study-${key}`) ?? fallback
  } catch {
    return fallback // private mode
  }
}

function remember(key: string, value: string) {
  try {
    localStorage.setItem(`stet-study-${key}`, value)
  } catch {
    /* private mode */
  }
}

/** Study any number of words, whether or not they are due. */
export function StudyPage() {
  const navigate = useNavigate()
  const decks = useDecks().data
  const words = useHealth().data?.words
  const settings = useStudySettings().data
  const saveSettings = useSaveSettings()
  const [number, setNumber] = useState(() => remembered('count', '25'))
  const [mode, setMode] = useState(() => {
    const last = remembered('mode', 'mixed')
    return MODES.find((m) => m.value === last)?.value ?? 'mixed'
  })
  const [chosenPairs, setChosenPairs] = useState<number>()
  const pairs = chosenPairs ?? settings?.pairs_per_match ?? 6
  const [deck, setDeck] = useState('')
  const available = deck ? decks?.find((d) => `${d.id}` === deck)?.words : words

  const start = () => {
    remember('count', number)
    remember('mode', mode)
    const params = new URLSearchParams({ count: number, mode })
    if (deck) params.set('deck', deck)
    if (mode === 'match') {
      params.set('pairs', `${pairs}`)
      if (settings && pairs !== settings.pairs_per_match) {
        saveSettings.mutate({ pairs_per_match: pairs })
      }
    }
    navigate(`/study/session?${params}`)
  }

  return (
    <div className="mx-auto max-w-2xl">
      <Card className="p-5 sm:p-8">
        <h1 className="text-3xl font-semibold">Study</h1>
        <p className="mt-2 mb-6 text-lg text-gray-600">
          Pick how many words you want, on top of today’s review.
        </p>
        <form
          className="space-y-5"
          onSubmit={(event) => {
            event.preventDefault()
            start()
          }}
        >
          <div>
            <Field label="How many words">
              <Input
                type="number"
                required
                autoFocus
                min={1}
                max={available}
                className="h-14 max-w-36 text-2xl"
                value={number}
                onFocus={(event) => event.target.select()}
                onChange={(event) => setNumber(event.target.value)}
              />
            </Field>
            <div className="mt-2 flex flex-wrap gap-2">
              {[...QUICK_PICKS.filter((n) => !available || n < available), available]
                .filter((n) => n !== undefined)
                .map((n) => (
                  <button
                    key={n}
                    type="button"
                    aria-pressed={number === `${n}`}
                    className={buttonClass(
                      'secondary',
                      'px-3 aria-pressed:border-blue-600 aria-pressed:bg-blue-50 aria-pressed:text-blue-700',
                    )}
                    onClick={() => setNumber(`${n}`)}
                  >
                    {n === available ? `All ${n.toLocaleString()}` : n}
                  </button>
                ))}
            </div>
          </div>
          <Field label="From">
            <Select
              className="sm:max-w-96"
              value={deck}
              onChange={(event) => {
                const chosen = decks?.find((d) => `${d.id}` === event.target.value)
                setDeck(event.target.value)
                if (chosen && Number(number) > chosen.words) setNumber(`${chosen.words}`)
              }}
            >
              <option value="">All words{words ? ` (${words.toLocaleString()})` : ''}</option>
              {decks?.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.words})
                </option>
              ))}
            </Select>
          </Field>
          <div className="flex flex-wrap gap-4">
            <div className="w-full sm:max-w-96">
              <Field label="Question type">
                <Select value={mode} onChange={(event) => setMode(event.target.value as StudyMode)}>
                  {MODES.map(({ value, label }) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            {mode === 'match' && (
              <div className="w-32">
                <Field label="Pairs at a time">
                  <Select
                    value={pairs}
                    onChange={(event) => setChosenPairs(Number(event.target.value))}
                  >
                    {PAIR_CHOICES.map((n) => (
                      <option key={n}>{n}</option>
                    ))}
                  </Select>
                </Field>
              </div>
            )}
          </div>
          <Button type="submit" className="w-full text-lg sm:w-auto sm:px-8 sm:py-3">
            {buttonLabel(Number(number), mode, pairs, available)}
          </Button>
        </form>
        <ul className="mt-6 list-disc space-y-1 border-t border-gray-200 pt-4 pl-5 text-gray-600">
          <li>Words you haven’t studied yet come first, then the ones you saw longest ago.</li>
          {mode === 'match' ? (
            <li>
              Matching is a warm-up. New words stay new, and it never moves a review later. A miss
              on a word you’re studying brings it back tomorrow.
            </li>
          ) : (
            <>
              <li>A new word you study here joins your daily reviews.</li>
              <li>
                If a word isn’t due yet, a right answer leaves its schedule alone and a miss brings
                it back tomorrow.
              </li>
            </>
          )}
          {mode === 'choose_synonym' && <li>Only words with listed synonyms can come up.</li>}
        </ul>
      </Card>
    </div>
  )
}

function buttonLabel(words: number, mode: StudyMode, pairs: number, available?: number): string {
  if (!(words > 0)) return 'Study'
  if (mode !== 'match') return `Study ${count(words, 'word')}`
  // Matching fills its last round, unless the deck runs out.
  const rounds = Math.ceil(words / pairs)
  const total = Math.min(rounds * pairs, available ?? Infinity)
  return `Match ${count(total, 'word')} in ${count(rounds, 'round')}`
}
