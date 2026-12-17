import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Check, X } from 'lucide-react'
import { Button, ErrorNote, Input, Kbd } from '@/components/shared/ui'
import { useHint } from '@/lib/queries'
import { cn, count } from '@/lib/utils'
import type { Question } from '@/types'

const TASKS = {
  choose_meaning: 'What does it mean?',
  choose_word: 'Which word is it?',
  type_word: 'Type the word',
  choose_synonym: 'Which is closest in meaning?',
}

/** One question. Once answered, the feedback is passed in as children. */
export function QuestionView({
  question,
  choice,
  rightChoice,
  pending,
  nearMiss,
  error,
  onAnswer,
  children,
}: {
  question: Question
  choice?: number
  rightChoice?: number
  pending: boolean
  nearMiss?: string
  error?: string
  onAnswer: (given: { choice?: number; text?: string }, responseMs: number) => void
  children: ReactNode
}) {
  const answered = Boolean(children)
  const shownAt = useRef(0)
  useEffect(() => {
    shownAt.current = performance.now()
  }, [])

  const give = (given: { choice?: number; text?: string }) => {
    if (!answered && !pending) onAnswer(given, Math.round(performance.now() - shownAt.current))
  }

  const isWord = question.mode === 'choose_meaning' || question.mode === 'choose_synonym'
  return (
    <>
      <div className="py-4 sm:py-8">
        <h1
          className={cn(
            'text-balance break-words',
            isWord ? 'font-word text-5xl font-semibold' : 'text-2xl leading-snug sm:text-3xl',
          )}
        >
          {question.prompt}
        </h1>
        <p className="mt-2 text-lg text-gray-600">
          <span className="font-word italic">{question.pos}</span>
        </p>
        {question.sentence && !answered && <Sentence text={question.sentence} />}
      </div>

      {question.mode === 'type_word' ? (
        !answered && (
          <TypedAnswer question={question} pending={pending} nearMiss={nearMiss} onAnswer={give} />
        )
      ) : (
        <Choices
          question={question}
          choice={choice}
          rightChoice={rightChoice}
          answered={answered}
          onChoose={give}
        />
      )}
      {error && !answered && (
        <div className="mt-4">
          <ErrorNote>{error} Your answer wasn’t saved, so try it again.</ErrorNote>
        </div>
      )}
      {children}
    </>
  )
}

/** An extra clue under the definition. */
function Sentence({ text }: { text: string }) {
  return (
    <p className="mt-4 border-l-2 border-gray-300 pl-3 font-word text-lg leading-relaxed text-gray-700">
      {text.split('____').map((part, i) => (
        <span key={i}>
          {i > 0 && (
            <span
              role="img"
              aria-label="blank"
              className="mx-0.5 inline-block w-20 border-b-2 border-gray-500"
            />
          )}
          {part}
        </span>
      ))}
    </p>
  )
}

function Choices({
  question,
  choice,
  rightChoice,
  answered,
  onChoose,
}: {
  question: Question
  choice?: number
  rightChoice?: number
  answered: boolean
  onChoose: (given: { choice?: number }) => void
}) {
  const choose = useRef(onChoose)
  useEffect(() => {
    choose.current = onChoose
  })
  useEffect(() => {
    if (answered) return
    const onKey = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || event.repeat) return
      const number = Number(event.key)
      if (event.key === '0') choose.current({})
      else if (number >= 1 && number <= question.options.length) {
        choose.current({ choice: number - 1 })
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [answered, question])

  return (
    <div role="group" aria-label={TASKS[question.mode]}>
      <p className="mb-2 text-gray-600">{TASKS[question.mode]}</p>
      <ul className="space-y-2">
        {question.options.map((option, i) => {
          const right = answered && i === rightChoice
          const wrong = answered && i === choice && !right
          return (
            // On a phone, make room for the feedback.
            <li key={option} className={cn(answered && !right && !wrong && 'max-sm:hidden')}>
              <button
                type="button"
                disabled={answered}
                onClick={() => onChoose({ choice: i })}
                className={cn(
                  'flex min-h-14 w-full items-center gap-3 rounded-lg border px-4 py-2.5 text-left text-lg leading-snug',
                  question.mode === 'choose_word' && 'font-word text-xl font-semibold',
                  !answered && 'border-gray-300 bg-white hover:border-blue-500 hover:bg-blue-50',
                  !answered && i === choice && 'border-blue-500 bg-blue-50',
                  answered && 'border-gray-200 bg-white',
                  right && 'border-green-700 bg-green-50 text-green-900',
                  wrong && 'border-red-700 bg-red-50 text-red-900',
                  answered && !right && !wrong && 'text-gray-500',
                )}
              >
                <span className="w-5 shrink-0 text-center font-sans text-base font-normal text-gray-500">
                  {right ? (
                    <Check className="size-5 text-green-700" aria-label="Right answer" />
                  ) : wrong ? (
                    <X className="size-5 text-red-700" aria-label="Your answer" />
                  ) : (
                    i + 1
                  )}
                </span>
                {option}
              </button>
            </li>
          )
        })}
      </ul>
      {!answered && (
        <Button variant="quiet" className="mt-3" onClick={() => onChoose({})}>
          I don’t know <Kbd>0</Kbd>
        </Button>
      )}
    </div>
  )
}

function TypedAnswer({
  question,
  pending,
  nearMiss,
  onAnswer,
}: {
  question: Question
  pending: boolean
  nearMiss?: string
  onAnswer: (given: { text?: string }) => void
}) {
  const [text, setText] = useState('')
  const hint = useHint()
  const input = useRef<HTMLInputElement>(null)

  const getHint = () => {
    if (!hint.data && !hint.isPending) hint.mutate(question.id)
    input.current?.focus()
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (text.trim()) onAnswer({ text })
        input.current?.select()
      }}
    >
      <label className="mb-2 block text-gray-600" htmlFor="typed-answer">
        {TASKS.type_word}
      </label>
      <Input
        ref={input}
        id="typed-answer"
        autoFocus
        autoCapitalize="none"
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        enterKeyHint="done"
        maxLength={200}
        className="h-16 px-4 font-word text-3xl"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === '?') {
            event.preventDefault()
            getHint()
          } else if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
            event.preventDefault()
            onAnswer({})
          }
        }}
      />
      <div aria-live="polite">
        {nearMiss && <p className="mt-3 rounded-md bg-amber-50 p-3 text-amber-900">{nearMiss}</p>}
        {hint.data && (
          <p className="mt-3 text-gray-700">
            It starts with “{hint.data.first_letter}” and has {count(hint.data.letters, 'letter')}.
          </p>
        )}
        {hint.error && <p className="mt-3 text-red-800">{hint.error.message}</p>}
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button type="submit" disabled={pending || !text.trim()}>
          Check <Kbd>Enter</Kbd>
        </Button>
        {!hint.data && (
          <Button variant="secondary" onClick={getHint}>
            Hint <Kbd>?</Kbd>
          </Button>
        )}
        <Button variant="quiet" disabled={pending} onClick={() => onAnswer({})}>
          I don’t know <Kbd>⌘ Enter</Kbd>
        </Button>
      </div>
    </form>
  )
}
