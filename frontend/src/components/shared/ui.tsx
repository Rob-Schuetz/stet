import { useEffect, useRef, type ComponentProps, type ReactNode } from 'react'
import { CircleAlert, Loader2, X } from 'lucide-react'
import { cn } from '@/lib/utils'

type Variant = 'primary' | 'secondary' | 'quiet'

export function buttonClass(variant: Variant = 'primary', className?: string) {
  return cn(
    'inline-flex min-h-11 items-center justify-center gap-2 rounded-md px-4 py-2 font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 sm:min-h-10',
    variant === 'primary' && 'bg-blue-600 text-on-accent hover:opacity-90',
    variant === 'secondary' && 'border border-gray-300 bg-white text-gray-700 hover:bg-gray-50',
    variant === 'quiet' && 'px-3 text-blue-700 hover:bg-blue-50',
    className,
  )
}

export function Button({
  variant,
  className,
  type = 'button',
  ...props
}: ComponentProps<'button'> & { variant?: Variant }) {
  return <button type={type} className={buttonClass(variant, className)} {...props} />
}

export function IconButton({ className, ...props }: ComponentProps<'button'> & { 'aria-label': string }) {
  return (
    <button
      type="button"
      className={cn(
        'grid size-11 shrink-0 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900',
        className,
      )}
      {...props}
    />
  )
}

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <section className={cn('rounded-lg border border-gray-200 bg-white shadow-sm', className)}>
      {children}
    </section>
  )
}

export function Pill({
  children,
  tone = 'gray',
}: {
  children: ReactNode
  tone?: 'gray' | 'amber' | 'blue'
}) {
  const tones = {
    gray: 'bg-gray-100 text-gray-700',
    amber: 'bg-amber-100 text-amber-800',
    blue: 'bg-blue-100 text-blue-800',
  }
  return (
    <span
      className={cn(
        'inline-block shrink-0 rounded-full px-2 py-0.5 text-xs font-medium',
        tones[tone],
      )}
    >
      {children}
    </span>
  )
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="hidden rounded border border-current/30 px-1.5 font-sans text-xs leading-5 opacity-70 lg:inline-block">
      {children}
    </kbd>
  )
}

export function Spinner({ label }: { label: string }) {
  return (
    <div role="status" className="flex items-center gap-2 text-gray-600">
      <Loader2 className="size-5 shrink-0 animate-spin" />
      {label}
    </div>
  )
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <div role="alert" className="flex gap-2 rounded-md bg-red-50 p-3 text-red-800">
      <CircleAlert className="mt-0.5 size-5 shrink-0" />
      <div className="min-w-0">{children}</div>
    </div>
  )
}

const FIELD =
  'w-full rounded-md border border-gray-300 bg-white px-3 text-base text-gray-900 placeholder:text-gray-500 focus:border-blue-500 focus:outline-2 focus:outline-offset-0 focus:outline-blue-500'

export function Input({ className, ...props }: ComponentProps<'input'>) {
  return <input className={cn(FIELD, 'h-11', className)} {...props} />
}

export function Textarea({ className, ...props }: ComponentProps<'textarea'>) {
  return (
    <textarea className={cn(FIELD, 'field-sizing-content min-h-11 py-2', className)} {...props} />
  )
}

export function Select({ className, ...props }: ComponentProps<'select'>) {
  return <select className={cn(FIELD, 'h-11 truncate', className)} {...props} />
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string
  hint?: string
  children: ReactNode
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-gray-700">
        {label}
        {hint && <span className="font-normal text-gray-500"> ({hint})</span>}
      </span>
      {children}
    </label>
  )
}

/** A modal dialog. Fills the screen on a phone. */
export function Modal({
  title,
  onClose,
  children,
}: {
  title: string
  onClose: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    // Otherwise the browser picks the Close button, which comes first.
    dialog?.querySelector<HTMLElement>('input, textarea')?.focus()
    return () => dialog?.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      onPointerDown={(event) => event.target === ref.current && onClose()}
      className="m-0 h-dvh max-h-none w-full max-w-none bg-white text-gray-900 backdrop:bg-black/40 sm:mx-auto sm:mt-[10vh] sm:h-fit sm:max-h-[80vh] sm:max-w-lg sm:rounded-lg"
    >
      <div className="min-h-full p-4 sm:p-5">
        <header className="mb-3 flex items-center justify-between">
          <h2 className="text-lg font-semibold">{title}</h2>
          <IconButton aria-label="Close" onClick={onClose} className="-mr-2">
            <X className="size-5" />
          </IconButton>
        </header>
        {children}
      </div>
    </dialog>
  )
}
