import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ForecastChart } from '@/components/progress/ForecastChart'
import { Card, ErrorNote, Spinner } from '@/components/shared/ui'
import { useStats } from '@/lib/queries'
import { cn, count, shortDate } from '@/lib/utils'
import type { ForecastDay, Stats } from '@/types'

/** With fewer reviews than this, one answer moves the recall rate too much. */
const ENOUGH_REVIEWS = 20

export function ProgressPage() {
  const { data: stats, error } = useStats()
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-2xl font-semibold">Progress</h1>
      {error ? (
        <ErrorNote>{error.message}</ErrorNote>
      ) : stats ? (
        <>
          <Section title="Your words">
            <Strengths words={stats.words} />
          </Section>
          <Section title="Recall">
            <Recall recall={stats.recall} />
          </Section>
          <Section title={`The next ${stats.forecast.length} days`}>
            <p className="mb-4 text-gray-600">{outlook(stats.forecast)}</p>
            <ForecastChart days={stats.forecast} />
          </Section>
          <Section title="Words you miss most">
            <MostMissed words={stats.most_missed} />
          </Section>
        </>
      ) : (
        <Spinner label="Loading your progress…" />
      )}
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card className="p-5 sm:px-8 sm:py-6">
      <h2 className="mb-3 text-lg font-semibold">{title}</h2>
      {children}
    </Card>
  )
}

const STRENGTHS = [
  { key: 'strong', label: 'Strong', about: 'lasts over 30 days', color: 'bg-blue-800' },
  { key: 'medium', label: 'Medium', about: 'lasts 7 to 30 days', color: 'bg-blue-600' },
  { key: 'weak', label: 'Weak', about: 'lasts under 7 days', color: 'bg-blue-400' },
  { key: 'unchecked', label: 'Marked as known', about: 'not checked yet', color: 'bg-gray-400' },
  { key: 'new', label: 'New', about: 'not studied yet', color: 'bg-gray-200' },
] as const

function Strengths({ words }: { words: Stats['words'] }) {
  return (
    <>
      <div className="mb-3 flex h-2 gap-0.5 overflow-hidden rounded-full" aria-hidden>
        {STRENGTHS.filter(({ key }) => words[key] > 0).map(({ key, color }) => (
          <div key={key} className={cn('min-w-1', color)} style={{ flexGrow: words[key] }} />
        ))}
      </div>
      <ul>
        {STRENGTHS.map(({ key, label, about, color }) => (
          <li
            key={key}
            className="flex items-center gap-3 border-b border-gray-100 py-2 last:border-0"
          >
            <span className={cn('size-3 shrink-0 rounded-sm', color)} aria-hidden />
            <span className="flex-1">
              {label} <span className="text-gray-600">{about}</span>
            </span>
            <span className="font-semibold tabular-nums">{words[key].toLocaleString()}</span>
          </li>
        ))}
      </ul>
      {words.suspended > 0 && (
        <p className="mt-2 text-sm text-gray-600">
          {count(words.suspended, 'suspended word')} not included.
        </p>
      )}
    </>
  )
}

function Recall({ recall }: { recall: Stats['recall'] }) {
  const { days, remembered, asked, target } = recall
  const goal = `Your target is ${Math.round(target * 100)}%.`
  if (asked < ENOUGH_REVIEWS) {
    return (
      <p className="text-gray-600">
        {asked === 0
          ? 'This shows how often you remember a word when it comes back for review. None have come back yet.'
          : `You remembered ${remembered} of the first ${count(asked, 'word')} to come back for review. The rate shows up after ${ENOUGH_REVIEWS}.`}{' '}
        {goal}
      </p>
    )
  }
  return (
    <div className="items-baseline gap-5 sm:flex">
      <p className="text-5xl font-semibold">{Math.round((remembered / asked) * 100)}%</p>
      <p className="mt-2 text-gray-600">
        You remembered a word in {remembered.toLocaleString()} of {count(asked, 'review')} over the
        last {days} days. {goal}
      </p>
    </div>
  )
}

function outlook(days: ForecastDay[]): string {
  const totals = days.map((day) => day.reviews + day.new)
  const sum = totals.reduce((a, b) => a + b, 0)
  if (!sum) return 'Nothing is coming up.'
  const most = Math.max(...totals)
  const busiest = shortDate(days[totals.indexOf(most)].day)
  const average = Math.max(1, Math.round(sum / days.length))
  return `About ${count(average, 'word')} a day if you study every day. The busiest day looks like ${busiest}, with ${most}.`
}

function MostMissed({ words }: { words: Stats['most_missed'] }) {
  if (!words.length) {
    return (
      <p className="text-gray-600">Words you get wrong on two or more days will show up here.</p>
    )
  }
  return (
    <ul>
      {words.map((word) => (
        <li key={word.term_id} className="border-b border-gray-100 last:border-0">
          <Link
            to={`/words?word=${word.term_id}`}
            className="-mx-2 block rounded-md px-2 py-2.5 hover:bg-gray-50"
          >
            <span className="font-word text-lg font-semibold">{word.word}</span>
            <span className="block text-gray-600">{word.definition}</span>
            <span className="block text-sm text-gray-500">
              Missed on {word.days_missed} of {word.days_studied} days
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}
