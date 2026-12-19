import { useEffect, useRef, useState } from 'react'
import { SessionFrame, Summary, type Result } from './SessionFrame'
import { Button, ErrorNote, Kbd } from '@/components/shared/ui'
import { useMatch } from '@/lib/queries'
import { clearSession, saveSession } from '@/lib/sessionStore'
import { cn } from '@/lib/utils'
import type { MatchBoard } from '@/types'

/** Words are picked with 1 to 9 and 0, meanings with A to J. */
const WORD_KEYS = '1234567890'
const MEANING_KEYS = 'ABCDEFGHIJ'

export function MatchSession({
  boards,
  restore,
  storageKey,
  onLeave,
  onMore,
}: {
  boards: MatchBoard[]
  /** Where a refreshed session stood: the board it was on, and the boards before. */
  restore?: { round: number; results: Result[] }
  storageKey: string
  onLeave: () => void
  onMore?: () => void
}) {
  const [round, setRound] = useState(restore?.round ?? 0)
  const [solved, setSolved] = useState(restore?.results.length ?? 0)
  const [results, setResults] = useState<Result[]>(restore?.results ?? [])
  // Kept board by board: a refresh in the middle of one starts that board over.
  const [atRoundStart, setAtRoundStart] = useState(restore?.results ?? [])
  useEffect(() => {
    saveSession(storageKey, { kind: 'match', boards, round, results: atRoundStart })
  }, [storageKey, boards, round, atRoundStart])
  useEffect(() => () => clearSession(storageKey), [storageKey])
  const total = boards.reduce((sum, board) => sum + board.words.length, 0)
  const board = boards[round]

  return (
    <SessionFrame
      progress={total ? solved / total : 1}
      status={board && boards.length > 1 ? `${round + 1} of ${boards.length}` : ''}
      onLeave={onLeave}
    >
      {board ? (
        <Board
          key={board.words[0].id}
          board={board}
          last={round === boards.length - 1}
          onSolved={(result) => {
            setSolved((n) => n + 1)
            setResults((all) => [...all, result])
          }}
          onNext={() => {
            setAtRoundStart(results)
            setRound(round + 1)
            window.scrollTo(0, 0)
          }}
        />
      ) : (
        <Summary results={results} onLeave={onLeave} onMore={onMore} />
      )}
    </SessionFrame>
  )
}

type Pick = { side: 'word' | 'meaning'; index: number }

function Board({
  board,
  last,
  onSolved,
  onNext,
}: {
  board: MatchBoard
  last: boolean
  onSolved: (result: Result) => void
  onNext: () => void
}) {
  const [picked, setPicked] = useState<Pick | null>(null)
  // Word position -> meaning position, for the pairs found so far.
  const [pairs, setPairs] = useState<ReadonlyMap<number, number>>(new Map())
  const [missed, setMissed] = useState<ReadonlySet<number>>(new Set())
  const [wrong, setWrong] = useState<{ word: number; meaning: number } | null>(null)
  const match = useMatch()
  const pickedAt = useRef(0)
  useEffect(() => {
    pickedAt.current = performance.now()
  }, [])

  const done = pairs.size === board.words.length
  const solvedMeanings = new Set(pairs.values())

  const pick = (side: Pick['side'], index: number) => {
    const solved = side === 'word' ? pairs.has(index) : solvedMeanings.has(index)
    if (solved || match.isPending || index >= board.words.length) return
    setWrong(null)
    if (!picked || picked.side === side) {
      setPicked(picked?.side === side && picked.index === index ? null : { side, index })
      return
    }
    const word = side === 'word' ? index : picked.index
    const meaning = side === 'meaning' ? index : picked.index
    setPicked({ side: 'word', index: word })
    match.mutate(
      {
        question_id: board.words[word].id,
        choice: meaning,
        response_ms: Math.round(performance.now() - pickedAt.current),
      },
      {
        onSuccess: ({ correct }) => {
          pickedAt.current = performance.now()
          setPicked(null)
          if (correct) {
            setPairs(new Map(pairs).set(word, meaning))
            onSolved({ word: board.words[word].word, right: !missed.has(word) })
          } else {
            setMissed(new Set(missed).add(word))
            setWrong({ word, meaning })
          }
        },
        onError: () => setPicked(null),
      },
    )
  }

  const latest = useRef(pick)
  useEffect(() => {
    latest.current = pick
  })
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || event.repeat) return
      const word = WORD_KEYS.indexOf(event.key)
      const meaning = MEANING_KEYS.indexOf(event.key.toUpperCase())
      if (word >= 0) latest.current('word', word)
      else if (event.key.length === 1 && meaning >= 0) latest.current('meaning', meaning)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])

  const tile = (side: Pick['side'], index: number) => {
    const solved = side === 'word' ? pairs.has(index) : solvedMeanings.has(index)
    return {
      type: 'button' as const,
      disabled: solved,
      'aria-pressed': picked?.side === side && picked.index === index,
      onClick: () => pick(side, index),
      className: cn(
        'flex w-full items-center gap-2 rounded-lg border border-gray-300 bg-white px-2.5 py-2 text-left hover:border-blue-500 sm:gap-3 sm:px-3',
        'aria-pressed:border-blue-600 aria-pressed:bg-blue-50 aria-pressed:ring-1 aria-pressed:ring-blue-600',
        wrong?.[side] === index && 'border-red-700 bg-red-50',
        solved && 'border-green-200 bg-green-50 text-green-900 opacity-70 hover:border-green-200',
      ),
    }
  }

  return (
    <>
      <div className="flex min-h-14 items-center">
        <p role="status" className={cn('text-gray-600', wrong && 'font-medium text-red-700')}>
          {done
            ? 'All matched.'
            : wrong
              ? `That’s not what “${board.words[wrong.word].word}” means.`
              : 'Pick a word, then its meaning.'}
        </p>
      </div>
      {match.error && (
        <div className="mb-3">
          <ErrorNote>{match.error.message} Try that pair again.</ErrorNote>
        </div>
      )}
      <div className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-3 sm:gap-6">
        <ul className="space-y-2" aria-label="Words">
          {board.words.map(({ id, word }, i) => (
            <li key={id}>
              <button {...tile('word', i)}>
                <Kbd>{WORD_KEYS[i]}</Kbd>
                <span className="min-w-0 py-1 font-word text-lg leading-tight font-semibold hyphens-auto break-words">
                  {word}
                </span>
              </button>
            </li>
          ))}
        </ul>
        <ul className="space-y-2" aria-label="Meanings">
          {board.meanings.map((meaning, i) => (
            <li key={meaning}>
              <button {...tile('meaning', i)}>
                <Kbd>{MEANING_KEYS[i]}</Kbd>
                <span className="min-w-0 py-1 text-sm leading-snug sm:text-base">{meaning}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
      {done && (
        <div className="sticky bottom-0 -mx-4 mt-auto bg-[var(--c-app-bg)] px-4 pt-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
          <Button autoFocus className="w-full text-lg sm:w-auto sm:px-8" onClick={onNext}>
            {last ? 'Finish' : 'Next round'} <Kbd>Enter</Kbd>
          </Button>
        </div>
      )}
    </>
  )
}
