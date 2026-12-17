import { useEffect, useRef, useState } from 'react'
import { Check, Moon, Settings, Sun } from 'lucide-react'
import { cn } from '@/lib/utils'
import { ACCENTS, useTheme } from '@/lib/theme'

export function SettingsMenu() {
  const { dark, setDark, accent, setAccent } = useTheme()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onPointer = (event: PointerEvent) => {
      if (!ref.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      event.preventDefault() // only close the menu, not what is behind it
      setOpen(false)
    }
    document.addEventListener('pointerdown', onPointer)
    document.addEventListener('keydown', onKey, true)
    return () => {
      document.removeEventListener('pointerdown', onPointer)
      document.removeEventListener('keydown', onKey, true)
    }
  }, [open])

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="-mr-2 grid size-11 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
        aria-label="Appearance"
        aria-expanded={open}
      >
        <Settings className="size-5" />
      </button>

      {open && (
        <div className="absolute top-12 right-0 w-68 rounded-lg border border-gray-200 bg-white p-4 shadow-lg">
          <div className="mb-2 text-sm font-semibold text-gray-600">Theme</div>
          <div className="mb-4 flex gap-1">
            {[
              { label: 'Light', value: false, icon: Sun },
              { label: 'Dark', value: true, icon: Moon },
            ].map(({ label, value, icon: Icon }) => (
              <button
                key={label}
                type="button"
                onClick={() => setDark(value)}
                aria-pressed={dark === value}
                className={cn(
                  'flex h-11 flex-1 items-center justify-center gap-2 rounded-md',
                  dark === value ? 'bg-blue-50 text-blue-700' : 'text-gray-600 hover:bg-gray-100',
                )}
              >
                <Icon className="size-4" /> {label}
              </button>
            ))}
          </div>

          <div className="mb-2 text-sm font-semibold text-gray-600">Accent</div>
          <div className="flex justify-between">
            {ACCENTS.map(({ name, value }) => (
              <button
                key={value}
                type="button"
                onClick={() => setAccent(value)}
                style={{ background: value }}
                className="grid size-8 place-items-center rounded-full text-on-accent"
                aria-label={name}
                aria-pressed={accent === value}
              >
                {accent === value && <Check className="size-4" strokeWidth={3} />}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
