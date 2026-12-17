import { useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Download, Plus, Search, SlidersHorizontal } from 'lucide-react'
import { AddWord } from '@/components/words/AddWord'
import { WordDetail } from '@/components/words/WordDetail'
import {
  Button,
  buttonClass,
  Card,
  ErrorNote,
  Input,
  Kbd,
  Pill,
  Select,
  Spinner,
} from '@/components/shared/ui'
import { useDebounced, useShortcuts } from '@/lib/hooks'
import { useAddTerm, useDecks, useHealth, useTerms } from '@/lib/queries'
import { cn, count, wordKey } from '@/lib/utils'
import { PARTS_OF_SPEECH, type Term } from '@/types'

const FILTER_KEYS = ['deck', 'pos', 'show', 'sort']

export function WordsPage() {
  // The address holds the filters and the open word, so Back works as expected.
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(params.get('q') ?? '')
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [adding, setAdding] = useState<string | null>(null)
  const add = useAddTerm()
  const searchBox = useRef<HTMLInputElement>(null)

  const filter = (key: string) => params.get(key) ?? ''
  const openId = Number(params.get('word')) || null
  const editing = params.has('edit')
  const activeFilters = FILTER_KEYS.filter((key) => params.has(key)).length

  const health = useHealth()
  const decks = useDecks()
  const q = useDebounced(search.trim())
  const terms = useTerms({
    q,
    deck: filter('deck'),
    pos: filter('pos'),
    show: filter('show'),
    sort: filter('sort'),
  })
  const items = terms.data?.pages.flatMap((page) => page.items) ?? []
  const total = terms.data?.pages[0].total
  const hasExactMatch = items.some((term) => wordKey(term.word) === wordKey(q))

  const update = (changes: Record<string, string | null>, replace = true) =>
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous)
        for (const [key, value] of Object.entries(changes)) {
          if (value) next.set(key, value)
          else next.delete(key)
        }
        return next
      },
      { replace },
    )

  const open = (term: Term, edit = false) => {
    closeAdding()
    update({ word: `${term.id}`, edit: edit ? '1' : null }, openId !== null)
  }

  // Show a word that is still being written, or one that failed, before a new one.
  const startAdding = (word = '') =>
    setAdding(add.isPending || add.error ? add.variables.word : word)

  const closeAdding = () => {
    setAdding(null)
    if (!add.isPending) add.reset()
  }

  const move = (event: KeyboardEvent, step: number) => {
    if (editing || !items.length) return
    event.preventDefault()
    const at = items.findIndex((term) => term.id === openId)
    const next = items[at === -1 ? 0 : Math.min(Math.max(at + step, 0), items.length - 1)]
    open(next)
    document.getElementById(`word-${next.id}`)?.scrollIntoView({ block: 'nearest' })
  }

  useShortcuts({
    '/': (event) => {
      event.preventDefault()
      searchBox.current?.focus()
    },
    n: (event) => {
      event.preventDefault()
      startAdding()
    },
    ArrowDown: (event) => move(event, 1),
    ArrowUp: (event) => move(event, -1),
  })

  return (
    <>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Words</h1>
          <p className="text-gray-600">
            {health.data && decks.data
              ? `${count(health.data.words, 'word')} from ${count(decks.data.length, 'deck')}`
              : '\u00a0'}
          </p>
        </div>
        <div className="flex gap-2">
          <a href="/api/export.csv" download className={buttonClass('secondary')}>
            <Download className="size-4" /> Export <span className="sr-only">to CSV</span>
          </a>
          <Button onClick={() => startAdding()}>
            <Plus className="size-4" /> Add word <Kbd>N</Kbd>
          </Button>
        </div>
      </div>

      {adding === null && add.variables && !add.isIdle && (
        <AddStatus add={add} onOpen={open} onReopen={() => startAdding()} />
      )}

      <div className={cn('items-start gap-6', openId && 'lg:grid lg:grid-cols-[1fr_26rem]')}>
        <div className="min-w-0">
          <div className="mb-3 space-y-2">
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute top-3 left-3 size-5 text-gray-500" />
                <Input
                  ref={searchBox}
                  type="search"
                  aria-label="Search words, meanings and synonyms"
                  placeholder="Search words and meanings"
                  autoCapitalize="none"
                  autoComplete="off"
                  className="pl-10"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value)
                    update({ q: e.target.value.trim() })
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Escape') e.currentTarget.blur()
                  }}
                />
              </div>
              <Button
                variant="secondary"
                className="min-h-11 px-3 sm:hidden"
                aria-expanded={filtersOpen}
                onClick={() => setFiltersOpen((value) => !value)}
              >
                <SlidersHorizontal className="size-5" />
                <span className="sr-only">Filters</span>
                {activeFilters > 0 && <span>{activeFilters}</span>}
              </Button>
            </div>
            <div className={cn('grid-cols-2 gap-2 sm:grid sm:grid-cols-4', filtersOpen ? 'grid' : 'hidden')}>
              <Select
                aria-label="Deck"
                value={filter('deck')}
                onChange={(e) => update({ deck: e.target.value })}
              >
                <option value="">All decks</option>
                {decks.data?.map((deck) => (
                  <option key={deck.id} value={deck.id}>
                    {deck.name} ({deck.words})
                  </option>
                ))}
              </Select>
              <Select
                aria-label="Part of speech"
                value={filter('pos')}
                onChange={(e) => update({ pos: e.target.value })}
              >
                <option value="">Part of speech</option>
                {PARTS_OF_SPEECH.map((pos) => (
                  <option key={pos}>{pos}</option>
                ))}
              </Select>
              <Select
                aria-label="Show"
                value={filter('show')}
                onChange={(e) => update({ show: e.target.value })}
              >
                <option value="">All words</option>
                <option value="added">Added by you</option>
                <option value="no_example">No example sentence</option>
                <option value="suspended">Suspended</option>
              </Select>
              <Select
                aria-label="Sort"
                value={filter('sort')}
                onChange={(e) => update({ sort: e.target.value })}
              >
                <option value="">A to Z</option>
                <option value="newest">Newest first</option>
              </Select>
            </div>
          </div>

          {terms.error ? (
            <ErrorNote>
              <p>{terms.error.message}</p>
              <Button variant="secondary" className="mt-2" onClick={() => void terms.refetch()}>
                Try again
              </Button>
            </ErrorNote>
          ) : total === undefined ? (
            <Spinner label="Loading your words…" />
          ) : (
            <>
              {q && !hasExactMatch && !terms.isPlaceholderData && q === search.trim() && (
                <Button
                  variant="secondary"
                  className="mb-3 w-full justify-start"
                  onClick={() => startAdding(q)}
                >
                  <Plus className="size-4 shrink-0" />
                  <span className="truncate">Add “{q}”</span>
                </Button>
              )}
              {(q || activeFilters > 0) && (
                <p className="mb-2 text-sm text-gray-600" aria-live="polite">
                  {total ? count(total, 'word') : 'No words match.'}
                </p>
              )}
              {total > 0 && (
                <Card className="overflow-hidden">
                  <ul className={cn(terms.isPlaceholderData && 'opacity-60')}>
                    {items.map((term) => (
                      <WordRow
                        key={term.id}
                        term={term}
                        active={term.id === openId}
                        onOpen={() => {
                          if (!editing) open(term)
                        }}
                      />
                    ))}
                  </ul>
                </Card>
              )}
              {terms.hasNextPage && (
                <Button
                  variant="secondary"
                  className="mt-3 w-full"
                  disabled={terms.isFetchingNextPage}
                  onClick={() => void terms.fetchNextPage()}
                >
                  {terms.isFetchingNextPage ? 'Loading…' : 'Show more words'}
                </Button>
              )}
            </>
          )}
        </div>

        {openId && (
          <WordDetail
            key={openId}
            id={openId}
            editing={editing}
            onEdit={(value) => update({ edit: value ? '1' : null })}
            onClose={() => update({ word: null, edit: null })}
          />
        )}
      </div>

      {adding !== null && (
        <AddWord add={add} initialWord={adding} onClose={closeAdding} onOpen={open} />
      )}
    </>
  )
}

/** What happened to a word whose dialog was closed before Claude finished. */
function AddStatus({
  add,
  onOpen,
  onReopen,
}: {
  add: ReturnType<typeof useAddTerm>
  onOpen: (term: Term) => void
  onReopen: () => void
}) {
  const word = add.variables?.word.trim()
  return (
    <Card className="mb-4 p-3">
      {add.isPending ? (
        <Spinner label={`Claude is writing the entry for “${word}”…`} />
      ) : add.data ? (
        <div className="flex items-center justify-between gap-2">
          <span>Added “{add.data.word}”.</span>
          <Button variant="quiet" onClick={() => onOpen(add.data)}>
            Open word
          </Button>
        </div>
      ) : (
        <ErrorNote>
          <p>
            “{word}” wasn’t added. {add.error?.message}
          </p>
          <Button variant="secondary" className="mt-2" onClick={onReopen}>
            Show options
          </Button>
        </ErrorNote>
      )}
    </Card>
  )
}

function WordRow({
  term,
  active,
  onOpen,
}: {
  term: Term
  active: boolean
  onOpen: () => void
}) {
  const [first, ...others] = term.senses
  return (
    <li className="border-b border-gray-100 last:border-0">
      <button
        id={`word-${term.id}`}
        type="button"
        onClick={onOpen}
        aria-current={active || undefined}
        className={cn(
          'w-full scroll-mt-16 px-4 py-3 text-left -outline-offset-2 hover:bg-gray-50',
          active && 'bg-blue-50 hover:bg-blue-50',
        )}
      >
        <span className="flex items-center gap-2">
          <span className="truncate font-word text-xl font-semibold">{term.word}</span>
          {term.origin === 'added' && <Pill tone="blue">yours</Pill>}
          {term.suspended && <Pill tone="amber">suspended</Pill>}
        </span>
        <span className="line-clamp-2 text-gray-600">
          <span className="font-word italic">{first.pos}</span> {first.definition}
          {others.length > 0 && ` (+${count(others.length, 'meaning')})`}
        </span>
      </button>
    </li>
  )
}
