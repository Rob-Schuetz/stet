import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, buttonClass, Card, Field, Input, Select } from '@/components/shared/ui'
import { useDecks, useHealth } from '@/lib/queries'
import { count } from '@/lib/utils'

const QUICK_PICKS = [10, 25, 50, 100]
const LAST_COUNT_KEY = 'stet-study-count'

function lastCount(): string {
  try {
    return localStorage.getItem(LAST_COUNT_KEY) ?? '25'
  } catch {
    return '25' // private mode
  }
}

/** Study any number of words, whether or not they are due. */
export function StudyPage() {
  const navigate = useNavigate()
  const decks = useDecks().data
  const words = useHealth().data?.words
  const [number, setNumber] = useState(lastCount)
  const [deck, setDeck] = useState('')
  const available = deck ? decks?.find((d) => `${d.id}` === deck)?.words : words

  const start = () => {
    try {
      localStorage.setItem(LAST_COUNT_KEY, number)
    } catch {
      /* private mode */
    }
    const params = new URLSearchParams({ count: number })
    if (deck) params.set('deck', deck)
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
                    className={buttonClass('secondary', 'px-3 aria-pressed:border-blue-600 aria-pressed:bg-blue-50 aria-pressed:text-blue-700')}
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
          <Button type="submit" className="w-full text-lg sm:w-auto sm:px-8 sm:py-3">
            {Number(number) > 0 ? `Study ${count(Number(number), 'word')}` : 'Study'}
          </Button>
        </form>
        <ul className="mt-6 list-disc space-y-1 border-t border-gray-200 pt-4 pl-5 text-gray-600">
          <li>Words you haven’t studied yet come first, then the ones you saw longest ago.</li>
          <li>A new word you study here joins your daily reviews.</li>
          <li>
            If a word isn’t due yet, a right answer leaves its schedule alone and a miss brings it
            back tomorrow.
          </li>
        </ul>
      </Card>
    </div>
  )
}
