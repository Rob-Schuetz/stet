import type { CSSProperties, ReactNode, Ref } from 'react'
import { X } from 'lucide-react'
import { Button, Card, IconButton } from '@/components/shared/ui'
import { count } from '@/lib/utils'

export type Result = { word: string; right: boolean }

/** The full-screen frame around a session: a way out, and how far along you are. */
export function SessionFrame({
  ref,
  progress,
  status,
  onLeave,
  children,
}: {
  ref?: Ref<HTMLDivElement>
  /** From 0 to 1. */
  progress: number
  status: string
  onLeave: () => void
  children: ReactNode
}) {
  return (
    <div ref={ref} className="flex min-h-dvh flex-col pt-[env(safe-area-inset-top)]">
      <header className="mx-auto flex w-full max-w-2xl items-center gap-3 px-2 py-2 sm:px-4">
        <IconButton aria-label="End session" onClick={onLeave}>
          <X className="size-5" />
        </IconButton>
        <div
          role="progressbar"
          aria-label="Session progress"
          aria-valuenow={Math.round(progress * 100)}
          className="stet-progress flex-1"
          style={{ '--progress': `${progress * 100}%` } as CSSProperties}
        />
        <span className="min-w-16 pr-2 text-right text-sm text-gray-600">{status}</span>
      </header>
      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col px-4">{children}</main>
    </div>
  )
}

export function Summary({
  results,
  onLeave,
  onMore,
}: {
  results: Result[]
  onLeave: () => void
  /** Pull another batch. Only on the Study screen. */
  onMore?: () => void
}) {
  const missed = results.filter((r) => !r.right)
  const title = results.length
    ? 'Session finished'
    : onMore
      ? 'No words to study here'
      : 'Nothing left to study today'
  return (
    <Card className="my-4 p-5 sm:p-8">
      <h1 className="text-3xl font-semibold">{title}</h1>
      {results.length > 0 && (
        <p className="mt-2 text-lg text-gray-600">
          {results.length - missed.length} of {count(results.length, 'word')} right on the first
          try.
        </p>
      )}
      {missed.length > 0 && (
        <>
          <h2 className="mt-6 mb-1 font-semibold">Missed</h2>
          <p className="font-word text-xl leading-relaxed">
            {missed.map((r) => r.word).join(', ')}
          </p>
        </>
      )}
      <div className="mt-6 flex flex-wrap gap-2">
        {onMore && results.length > 0 && (
          <Button autoFocus onClick={onMore}>
            Study {results.length} more
          </Button>
        )}
        <Button
          autoFocus={!onMore || results.length === 0}
          variant={onMore && results.length > 0 ? 'secondary' : 'primary'}
          onClick={onLeave}
        >
          {onMore ? 'Done' : 'Back to today'}
        </Button>
      </div>
    </Card>
  )
}
