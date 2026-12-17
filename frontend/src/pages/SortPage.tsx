import { useRef, useState, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, Card, ErrorNote, Kbd, Spinner } from '@/components/shared/ui'
import { useSaveSort, useSortBatch } from '@/lib/queries'
import { count } from '@/lib/utils'
import type { SortBatch } from '@/types'

/** Quick sort: 50 words at a time, tick the ones you know. */
export function SortPage() {
  const navigate = useNavigate()
  const { data: batch, error } = useSortBatch()
  const save = useSaveSort()
  const [known, setKnown] = useState<ReadonlySet<number>>(new Set())
  const [last, setLast] = useState<{ ids: number[]; known: ReadonlySet<number> } | null>(null)

  if (error) return <ErrorNote>{error.message}</ErrorNote>
  if (!batch) return <Spinner label="Loading words to sort…" />

  const submit = () => {
    const ids = batch.words.map((w) => w.id)
    save.mutate(
      ids.map((id) => ({ term_id: id, known: known.has(id) })),
      {
        onSuccess: () => {
          setLast({ ids, known })
          setKnown(new Set())
          window.scrollTo(0, 0)
        },
      },
    )
  }
  const undo = () => {
    if (!last) return
    save.mutate(
      last.ids.map((id) => ({ term_id: id, known: null })),
      {
        onSuccess: () => {
          setKnown(last.known)
          setLast(null)
        },
      },
    )
  }

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="text-2xl font-semibold">Quick sort</h1>
      <p className="mt-1 mb-4 text-gray-600">
        Tick each word you could define without looking. Sometime in the next two weeks you’ll
        get its meaning and type the word, as a check. The rest stay in line as new words.
      </p>
      {last && (
        <Card className="mb-4 flex items-center justify-between gap-2 py-1 pr-1 pl-4">
          <span>
            Saved: {last.known.size} known, {last.ids.length - last.known.size} to learn.
          </span>
          <Button variant="quiet" disabled={save.isPending} onClick={undo}>
            Undo
          </Button>
        </Card>
      )}
      {batch.words.length === 0 ? (
        <Card className="p-5">
          <p className="mb-4 text-lg">Every word is sorted.</p>
          <Button onClick={() => navigate('/')}>Back to today</Button>
        </Card>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            submit()
          }}
        >
          <WordChecklist key={batch.words[0].id} batch={batch} known={known} onChange={setKnown} />
          <div className="sticky bottom-0 -mx-4 mt-4 border-t border-gray-200 bg-white px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:mx-0 sm:rounded-t-lg sm:border-x">
            {save.error && (
              <div className="mb-3">
                <ErrorNote>{save.error.message}</ErrorNote>
              </div>
            )}
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <Button type="submit" disabled={save.isPending}>
                {save.isPending ? 'Saving…' : 'Save and continue'} <Kbd>⌘ Enter</Kbd>
              </Button>
              <span className="text-sm text-gray-600">
                {known.size} of {batch.words.length} known, {count(batch.remaining, 'word')} left
              </span>
            </div>
          </div>
        </form>
      )}
    </div>
  )
}

function WordChecklist({
  batch,
  known,
  onChange,
}: {
  batch: SortBatch
  known: ReadonlySet<number>
  onChange: (known: ReadonlySet<number>) => void
}) {
  const list = useRef<HTMLUListElement>(null)
  const [shown, setShown] = useState<ReadonlySet<number>>(new Set())

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter') {
      // Enter alone would save by accident.
      if (event.metaKey || event.ctrlKey) list.current?.closest('form')?.requestSubmit()
      if (event.target instanceof HTMLInputElement) event.preventDefault()
      return
    }
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key]
    if (!step) return
    event.preventDefault()
    const boxes = [...(list.current?.querySelectorAll('input') ?? [])]
    const row = (event.target as HTMLElement).closest('li')
    const at = boxes.findIndex((box) => row?.contains(box))
    boxes[at + step]?.focus()
  }

  return (
    <Card className="overflow-hidden">
      <ul ref={list} onKeyDown={onKeyDown}>
        {batch.words.map(({ id, word, meanings }, i) => (
          <li key={id} className="border-b border-gray-100 last:border-0 has-checked:bg-blue-50">
            <div className="flex items-center">
              <label className="flex min-h-13 flex-1 cursor-pointer items-center gap-3 pl-4">
                <input
                  type="checkbox"
                  autoFocus={i === 0}
                  className="size-5 shrink-0 scroll-mt-20 scroll-mb-28 accent-blue-600"
                  checked={known.has(id)}
                  onChange={(event) => {
                    const next = new Set(known)
                    if (event.target.checked) next.add(id)
                    else next.delete(id)
                    onChange(next)
                  }}
                />
                <span className="font-word text-xl font-semibold">{word}</span>
              </label>
              {!shown.has(id) && (
                <Button
                  variant="quiet"
                  className="mr-1 font-normal"
                  aria-label={`Show the meaning of ${word}`}
                  onClick={() => setShown(new Set(shown).add(id))}
                >
                  Show
                </Button>
              )}
            </div>
            {shown.has(id) && (
              <div className="pr-4 pb-3 pl-12 text-gray-600">
                {meanings.map((meaning) => (
                  <p key={meaning}>{meaning}</p>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>
    </Card>
  )
}
