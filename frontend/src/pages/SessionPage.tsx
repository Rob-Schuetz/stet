import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { FeedbackView } from '@/components/study/FeedbackView'
import { MatchSession } from '@/components/study/MatchSession'
import { QuestionView } from '@/components/study/QuestionView'
import { SessionFrame, Summary, type Result } from '@/components/study/SessionFrame'
import { Button, ErrorNote, Spinner } from '@/components/shared/ui'
import { useAnswer, useSession } from '@/lib/queries'
import { clearSession, loadSession, saveSession } from '@/lib/sessionStore'
import type { Feedback, MatchBoard, Question, StudyMode, StudyRequest } from '@/types'

/** A missed word comes back after this many other questions. */
const ASK_AGAIN_AFTER = 5

/** Where a session stands, kept so a refresh can pick it up again. */
type SavedSession =
  | {
      kind: 'questions'
      questions: Question[]
      queue: Question[]
      feedback: Feedback | null
      choice?: number
      results: [number, Result][]
    }
  | { kind: 'match'; boards: MatchBoard[]; round: number; results: Result[] }

/** Asks questions one at a time. The daily review and the Study screen share it. */
export function SessionPage({ kind }: { kind: 'today' | 'study' }) {
  const navigate = useNavigate()
  const client = useQueryClient()
  const [params] = useSearchParams()
  const location = useLocation()
  const storageKey = location.pathname + location.search
  // Read once, on arrival. A refresh lands here with the session as it was.
  const [resumed, setResumed] = useState(() => loadSession<SavedSession>(storageKey))
  const request: StudyRequest | undefined =
    kind === 'study'
      ? {
          count: Number(params.get('count')) || 10,
          deck_id: Number(params.get('deck')) || undefined,
          mode: (params.get('mode') as StudyMode | null) ?? 'mixed',
          pairs: Number(params.get('pairs')) || undefined,
        }
      : undefined
  const session = useSession(request, !resumed)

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

  if (resumed) {
    const more =
      request &&
      (() => {
        clearSession(storageKey)
        setResumed(null)
      })
    return resumed.kind === 'match' ? (
      <MatchSession
        boards={resumed.boards}
        restore={resumed}
        storageKey={storageKey}
        onLeave={leave}
        onMore={more}
      />
    ) : (
      <Session
        questions={resumed.questions}
        restore={resumed}
        storageKey={storageKey}
        onLeave={leave}
        onMore={more}
      />
    )
  }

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
    return (
      <MatchSession
        boards={session.data.boards}
        storageKey={storageKey}
        onLeave={leave}
        onMore={onMore}
      />
    )
  }
  return (
    <Session
      questions={session.data.questions}
      storageKey={storageKey}
      onLeave={leave}
      onMore={onMore}
    />
  )
}

function Session({
  questions,
  restore,
  storageKey,
  onLeave,
  onMore,
}: {
  questions: Question[]
  restore?: Extract<SavedSession, { kind: 'questions' }>
  storageKey: string
  onLeave: () => void
  /** Pull another batch. Only on the Study screen. */
  onMore?: () => void
}) {
  const [queue, setQueue] = useState(restore?.queue ?? questions)
  const [feedback, setFeedback] = useState<Feedback | null>(restore?.feedback ?? null)
  const [choice, setChoice] = useState<number | undefined>(restore?.choice)
  // First tries only, by word.
  const [results, setResults] = useState<ReadonlyMap<number, Result>>(
    () => new Map(restore?.results),
  )

  // Saved after every step, so a refresh lands on the same question. A choice
  // waiting on the server is left out: until it answers, nothing has happened.
  useEffect(() => {
    saveSession<SavedSession>(storageKey, {
      kind: 'questions',
      questions,
      queue,
      feedback,
      choice: feedback ? choice : undefined,
      results: [...results],
    })
  }, [storageKey, questions, queue, feedback, choice, results])
  // Leaving the session for another screen ends it. A refresh never gets here.
  useEffect(() => () => clearSession(storageKey), [storageKey])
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
