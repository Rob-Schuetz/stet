import { useState, type KeyboardEvent, type PointerEvent } from 'react'
import { cn, shortDate } from '@/lib/utils'
import type { ForecastDay } from '@/types'

const SERIES = [
  { key: 'reviews', label: 'Reviews', color: 'bg-blue-600' },
  { key: 'new', label: 'New words', color: 'bg-gray-400' },
] as const

/** Words a day, as stacked columns: reviews at the bottom, new words on top. */
export function ForecastChart({ days }: { days: ForecastDay[] }) {
  const [active, setActive] = useState<number | null>(null)
  const most = Math.max(1, ...days.map(total))
  const step = axisStep(most)
  const top = step * Math.ceil(most / step)
  const ticks = Array.from({ length: top / step + 1 }, (_, i) => i * step).reverse()
  const height = (words: number) => `${(words / top) * 100}%`

  // The whole height of the chart responds, not just the bars.
  const point = (event: PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const at = Math.floor(((event.clientX - box.left) / box.width) * days.length)
    setActive(Math.min(Math.max(at, 0), days.length - 1))
  }
  const onKeyDown = (event: KeyboardEvent) => {
    const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
    if (!by) return
    event.preventDefault()
    const from = active ?? (by > 0 ? -1 : days.length)
    setActive(Math.min(Math.max(from + by, 0), days.length - 1))
  }

  return (
    <div>
      <ul className="mb-3 flex gap-4 text-sm text-gray-600">
        {SERIES.map(({ key, label, color }) => (
          <li key={key} className="flex items-center gap-1.5">
            <span className={cn('size-3 rounded-sm', color)} aria-hidden />
            {label}
          </li>
        ))}
      </ul>
      <div className="flex gap-2">
        <div
          className="flex h-40 flex-col justify-between text-right text-xs text-gray-500 tabular-nums"
          aria-hidden
        >
          {ticks.map((tick) => (
            <span key={tick} className="-my-2 leading-4">
              {tick}
            </span>
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <div
            role="img"
            aria-label="Words to study each day. The table below has the numbers."
            tabIndex={0}
            className="relative h-40 touch-pan-y"
            onPointerDown={point}
            onPointerMove={point}
            onPointerLeave={(event) => event.pointerType === 'mouse' && setActive(null)}
            onKeyDown={onKeyDown}
            onBlur={() => setActive(null)}
          >
            <div className="absolute inset-0 flex flex-col justify-between" aria-hidden>
              {ticks.map((tick) => (
                <div key={tick} className="h-px bg-gray-200" />
              ))}
            </div>
            <div className="absolute inset-0 flex gap-0.5" aria-hidden>
              {days.map((day, i) => (
                <div
                  key={day.day}
                  className={cn(
                    'flex flex-1 flex-col items-center justify-end gap-0.5',
                    active !== null && active !== i && 'opacity-50',
                  )}
                >
                  {[...SERIES]
                    .reverse()
                    .filter(({ key }) => day[key] > 0)
                    .map(({ key, color }) => (
                      <div
                        key={key}
                        className={cn('w-full max-w-6 first:rounded-t-sm', color)}
                        style={{ height: height(day[key]) }}
                      />
                    ))}
                </div>
              ))}
            </div>
            {active !== null && (
              <Tooltip day={days[active]} at={(active + 0.5) / days.length} />
            )}
          </div>
          <div className="relative mt-1 h-4 text-xs text-gray-500" aria-hidden>
            {[0, 7, 14, 21].map((i) => (
              <span
                key={i}
                // No room for the last one on the smallest phones.
                className={cn('absolute', i === 21 && 'max-[22.4rem]:hidden')}
                style={{ left: `${(i / days.length) * 100}%` }}
              >
                {shortDate(days[i].day)}
              </span>
            ))}
            <span className="absolute right-0">{shortDate(days[days.length - 1].day)}</span>
          </div>
        </div>
      </div>
      <details className="mt-3 text-gray-600">
        <summary className="w-fit cursor-pointer py-1 text-sm">Show the numbers</summary>
        <table className="mt-2 w-full max-w-sm text-sm tabular-nums">
          <thead>
            <tr className="text-right font-medium">
              <th className="text-left font-medium">Day</th>
              {SERIES.map(({ key, label }) => (
                <th key={key} className="font-medium">
                  {label}
                </th>
              ))}
              <th className="font-medium">Total</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day.day} className="border-t border-gray-100 text-right">
                <td className="py-1 text-left">{shortDate(day.day)}</td>
                <td>{day.reviews}</td>
                <td>{day.new}</td>
                <td className="font-semibold text-gray-900">{total(day)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}

function Tooltip({ day, at }: { day: ForecastDay; at: number }) {
  return (
    <div
      role="status"
      className="pointer-events-none absolute top-0 z-10 w-36 rounded-md border border-gray-200 bg-white p-2 text-sm shadow-md"
      // Lined up with its day, but never past either edge of the chart.
      style={{ left: `clamp(0px, calc(${at * 100}% - 4.5rem), calc(100% - 9rem))` }}
    >
      <p className="text-gray-600">{shortDate(day.day)}</p>
      <p className="text-base font-semibold">{total(day)} words</p>
      {SERIES.map(({ key, label, color }) => (
        <p key={key} className="flex items-center gap-1.5">
          <span className={cn('h-0.5 w-3', color)} aria-hidden />
          <span className="font-medium">{day[key]}</span>
          <span className="text-gray-600">{label.toLowerCase()}</span>
        </p>
      ))}
    </div>
  )
}

function total(day: ForecastDay): number {
  return day.reviews + day.new
}

/** A round number that gives at most four gridlines. */
function axisStep(most: number): number {
  return [1, 2, 5, 10, 20, 25, 50, 100].find((step) => most / step <= 4) ?? 200
}
