import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { FeedbackView } from '@/components/study/FeedbackView'
import { MatchSession } from '@/components/study/MatchSession'
import { QuestionView } from '@/components/study/QuestionView'
import { SessionFrame, Summary, type Result } from '@/components/study/SessionFrame'
import { Button, ErrorNote, Spinner } from '@/components/shared/ui'
import { useAnswer, useSession } from '@/lib/queries'
import type { Feedback, Question, StudyMode, StudyRequest } from '@/types'

/** A missed word comes back after this many other questions. */
const ASK_AGAIN_AFTER = 5

/** Asks questions one at a time. The daily review and the Study screen share it. */
export function SessionPage({ kind }: { kind: 'today' | 'study' }) {
  const navigate = useNavigate()
  const client = useQueryClient()
  const [params] = useSearchParams()
  const request: StudyRequest | undefined =
    kind === 'study'
      ? {
          count: Number(params.get('count')) || 10,
          deck_id: Number(params.get('deck')) || undefined,
          mode: (params.get('mode') as StudyMode | null) ?? 'mixed',
          pairs: Number(params.get('pairs')) || undefined,
        }
      : undefined
  const session = useSession(request)

  // Everything is saved answer by answer, so leaving is always safe.
  const leave = () => navigate(kind === 'study' ? '/study' : '/')
  useEffect(
    () => () => {
      for (const key of ['today', 'terms', 'term']) {
        void client.invalidateQueries({ queryKey: [key] })
      }
    },
    [client],
  )

  if (session.isFetching || !session.data) {
    return (
      <div className="mx-auto max-w-2xl p-6">
        {session.error && !session.isFetching ? (
          <ErrorNote>
            <p>{session.error.message}</p>
            <div className="mt-3 flex gap-2">
              <Button onClick={() => void session.refetch()}>Try again</Button>
              <Button variant="secondary" onClick={leave}>
                Go back
              </Button>
            </div>
          </ErrorNote>
        ) : (
          <Spinner label="Getting your words…" />
        )}
      </div>
    )
  }
  const onMore = request && (() => void session.refetch())
  if (request?.mode === 'match') {
    return <MatchSession boards={session.data.boards} onLeave={leave} onMore={onMore} />
  }
  return <Session questions={session.data.questions} onLeave={leave} onMore={onMore} />
}

function Session({
  questions,
  onLeave,
  onMore,
}: {
  questions: Question[]
  onLeave: () => void
  /** Pull another batch. Only on the Study screen. */
  onMore?: () => void
}) {
  const [queue, setQueue] = useState(questions)
  const [feedback, setFeedback] = useState<Feedback | null>(null)
  const [choice, setChoice] = useState<number>()
  // First tries only, by word.
  const [results, setResults] = useState<ReadonlyMap<number, Result>>(new Map())
  const answer = useAnswer()
  const screen = useRef<HTMLDivElement>(null)

  const question = queue[0]
  // Words answered right count as done. Missed ones are still in the queue.
  const progress = questions.length ? 1 - queue.length / questions.length : 1

  const submit = (given: { choice?: number; text?: string }, responseMs: number) => {
    setChoice(given.choice)
    answer.mutate(
      { question_id: question.id, ...given, response_ms: responseMs },
      {
        onSuccess: (reply) => {
          if (reply.result === 'near_miss') return
          const { id, word } = reply.term
          setFeedback(reply)
          if (!results.has(id)) {
            setResults(new Map(results).set(id, { word, right: reply.result === 'correct' }))
          }
        },
      },
    )
  }

  const next = () => {
    const rest = queue.slice(1)
    if (feedback?.again) rest.splice(ASK_AGAIN_AFTER, 0, feedback.again)
    // Drawn at once, so the text box can take focus within this tap. Phones
    // only open the keyboard for a focus that comes straight from a tap.
    flushSync(() => {
      setQueue(rest)
      setFeedback(null)
      setChoice(undefined)
      answer.reset()
    })
    window.scrollTo(0, 0)
    screen.current?.querySelector('input')?.focus()
  }

  const overridden = (nextReview: string | null) => {
    if (!feedback) return
    const { id, word } = feedback.term
    setFeedback({ ...feedback, result: 'correct', again: null, next_review: nextReview })
    setResults(new Map(results).set(id, { word, right: true }))
  }

  return (
    <SessionFrame
      ref={screen}
      progress={progress}
      status={question ? `${queue.length} left` : ''}
      onLeave={onLeave}
    >
      {!question ? (
        <Summary results={[...results.values()]} onLeave={onLeave} onMore={onMore} />
      ) : (
        <QuestionView
          key={question.id}
          question={question}
          choice={choice}
          rightChoice={feedback?.right_choice ?? undefined}
          pending={answer.isPending}
          nearMiss={answer.data?.result === 'near_miss' ? answer.data.message : undefined}
          error={answer.error?.message}
          onAnswer={submit}
        >
          {feedback && (
            <FeedbackView
              feedback={feedback}
              mode={question.mode}
              onNext={next}
              onOverridden={overridden}
            />
          )}
        </QuestionView>
      )}
    </SessionFrame>
  )
}
