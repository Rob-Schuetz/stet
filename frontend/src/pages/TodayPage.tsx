import { useNavigate } from 'react-router-dom'
import { BackupWarning } from '@/components/shared/BackupWarning'
import { Button, Card, ErrorNote, Kbd, Spinner } from '@/components/shared/ui'
import { useShortcuts } from '@/lib/hooks'
import { useToday } from '@/lib/queries'
import { count } from '@/lib/utils'
import type { Today } from '@/types'

export function TodayPage() {
  const navigate = useNavigate()
  const { data: today, error } = useToday()
  const ready = today !== undefined && today.due + today.new > 0

  useShortcuts({ s: () => ready && navigate('/review') })

  if (error) return <ErrorNote>{error.message}</ErrorNote>
  if (!today) return <Spinner label="Loading today…" />
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <BackupWarning />
      <Card className="p-5 sm:p-8">
        <h1 className="text-3xl font-semibold text-balance">{headline(today)}</h1>
        <p className="mt-2 text-lg text-gray-600">{details(today)}</p>
        {ready && (
          <Button
            className="mt-6 w-full text-lg sm:w-auto sm:px-8 sm:py-3"
            onClick={() => navigate('/review')}
          >
            {today.done ? 'Continue review' : 'Start review'} <Kbd>S</Kbd>
          </Button>
        )}
        {!ready && (
          <Button variant="secondary" className="mt-6" onClick={() => navigate('/study')}>
            Study more words
          </Button>
        )}
        {today.streak > 1 && (
          <p className="mt-6 border-t border-gray-200 pt-4 text-gray-600">
            You’ve studied {today.streak} days in a row.
          </p>
        )}
      </Card>

      {today.unsorted > 0 && (
        <Card className="p-5 sm:px-8">
          <h2 className="text-lg font-semibold">Sort out the words you already know</h2>
          <p className="mt-1 text-gray-600">
            {count(today.unsorted, 'word')} left to sort. Words you know get one quick check
            instead of starting from scratch.
          </p>
          <Button variant="secondary" className="mt-4" onClick={() => navigate('/sort')}>
            Quick sort
          </Button>
        </Card>
      )}
    </div>
  )
}

function headline({ due, new: fresh, done }: Today): string {
  if (due + fresh > 0) return `${count(due + fresh, 'word')} to study`
  return done ? 'You’re done for today' : 'Nothing to study today'
}

function details(today: Today): string {
  const { due, new: fresh, done, postponed, due_tomorrow: tomorrow } = today
  const parts = []
  if (due && fresh) parts.push(`${due} due for review and ${fresh} new.`)
  else if (due) parts.push(due === 1 ? 'It’s due for review.' : 'All due for review.')
  else if (fresh) parts.push(fresh === 1 ? 'It’s new.' : 'All new.')
  if (postponed) {
    parts.push(`${count(postponed, 'more word')} can wait, so no day gets too long.`)
    if (today.new_words_paused) parts.push('New words are paused until you catch up.')
  }
  if (!due && !fresh) {
    if (done) parts.push(`You studied ${count(done, 'word')}.`)
    parts.push(tomorrow ? `${count(tomorrow, 'review')} waiting tomorrow.` : 'No reviews are due tomorrow.')
  } else if (done) {
    parts.push(`${count(done, 'word')} done so far.`)
  }
  return parts.join(' ')
}
