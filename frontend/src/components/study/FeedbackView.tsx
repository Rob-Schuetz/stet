import { useEffect, useRef } from 'react'
import { SenseList } from '@/components/words/SenseView'
import { Button, ErrorNote, Kbd } from '@/components/shared/ui'
import { SpeakButton, speak } from '@/components/shared/SpeakButton'
import { useOverride } from '@/lib/queries'
import { cn, shortDate } from '@/lib/utils'
import type { Feedback, Question } from '@/types'

/** Shown after every answer: the word with everything there is to know about it. */
export function FeedbackView({
  feedback,
  mode,
  onNext,
  onOverridden,
}: {
  feedback: Feedback
  mode: Question['mode']
  onNext: () => void
  onOverridden: (nextReview: string | null) => void
}) {
  const { term, confused_with: other } = feedback
  const right = feedback.result === 'correct'
  const override = useOverride()
  const iWasRight = () => {
    if (right || override.isPending) return
    override.mutate(feedback.answer_id, { onSuccess: (r) => onOverridden(r.next_review) })
  }

  const latest = useRef({ iWasRight, word: term.word })
  useEffect(() => {
    latest.current = { iWasRight, word: term.word }
  })
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return
      if (event.key === 'r') latest.current.iWasRight()
      if (event.key === 'p') speak(latest.current.word)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])

  return (
    <>
      <section className="mt-4 rounded-lg border border-gray-200 bg-white p-4 sm:p-5">
        {mode === 'choose_meaning' || mode === 'choose_synonym' ? (
          <>
            <div className="mb-2 flex items-center justify-between gap-2">
              <p
                role="status"
                className={cn('font-semibold', right ? 'text-green-700' : 'text-red-700')}
              >
                {right ? 'Right' : 'Not quite'}
              </p>
              <SpeakButton word={term.word} className="-my-2 -mr-2" />
            </div>
            {/* The word is already at the top of the screen. */}
            <h2 className="sr-only">{term.word}</h2>
          </>
        ) : (
          <>
            <p
              role="status"
              className={cn('mb-2 font-semibold', right ? 'text-green-700' : 'text-red-700')}
            >
              {right ? 'Right' : 'Not quite'}
            </p>
            <div className="flex items-center gap-1">
              <h2 className="min-w-0 font-word text-4xl leading-tight font-semibold break-words">
                {term.word}
              </h2>
              <SpeakButton word={term.word} />
            </div>
          </>
        )}
        {feedback.message && <p className="text-gray-700">{feedback.message}</p>}
        <div className="mt-3">
          <SenseList term={term} />
        </div>
        {other && !right && (
          <p className="mt-4 border-t border-gray-200 pt-4 text-gray-700">
            You {mode === 'type_word' ? 'typed' : 'picked'}{' '}
            <span className="font-word text-lg font-semibold">{other.word}</span>:{' '}
            {other.definition}
          </p>
        )}
        <p className="mt-4 text-sm text-gray-600">
          {feedback.again && 'You’ll see it again in this session. '}
          {feedback.next_review && `Next review ${shortDate(feedback.next_review)}.`}
        </p>
      </section>
      <div className="sticky bottom-0 -mx-4 mt-auto bg-[var(--c-app-bg)] px-4 pt-2 pb-[max(1rem,env(safe-area-inset-bottom))]">
        {override.error && (
          <div className="mb-2">
            <ErrorNote>{override.error.message}</ErrorNote>
          </div>
        )}
        <div className="flex gap-2">
          <Button autoFocus className="flex-1 text-lg sm:flex-none sm:px-8" onClick={onNext}>
            Continue <Kbd>Enter</Kbd>
          </Button>
          {!right && (
            <Button variant="secondary" disabled={override.isPending} onClick={iWasRight}>
              I was right <Kbd>R</Kbd>
            </Button>
          )}
        </div>
      </div>
    </>
  )
}
