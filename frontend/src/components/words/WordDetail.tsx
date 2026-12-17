import { useState } from 'react'
import { ArrowLeft, ExternalLink, Pencil, X } from 'lucide-react'
import { SenseList } from './SenseView'
import { WordForm } from './WordForm'
import { Button, ErrorNote, IconButton, Kbd, Pill, Spinner } from '@/components/shared/ui'
import { useShortcuts } from '@/lib/hooks'
import { useDecks, useEditTerm, useTerm } from '@/lib/queries'
import { shortDate } from '@/lib/utils'
import type { Term } from '@/types'

/** One word in full. A side panel on a wide screen, a page of its own on a phone. */
export function WordDetail({
  id,
  editing,
  onEdit,
  onClose,
}: {
  id: number
  editing: boolean
  onEdit: (editing: boolean) => void
  onClose: () => void
}) {
  const { data: term, error } = useTerm(id)
  const [dirty, setDirty] = useState(false)

  const leave = (then: () => void) => {
    if (editing && dirty && !confirm('Discard your changes to this word?')) return
    setDirty(false)
    then()
  }
  const stopEditing = () => leave(() => onEdit(false))
  const close = () => leave(onClose)

  useShortcuts({
    Escape: editing ? stopEditing : close,
    e: (event) => {
      event.preventDefault()
      onEdit(true)
    },
  })

  return (
    <aside
      aria-label="Word details"
      className="fixed inset-0 z-40 overflow-y-auto bg-white pt-[env(safe-area-inset-top)] lg:sticky lg:inset-auto lg:top-20 lg:z-10 lg:max-h-[calc(100dvh-10.5rem)] lg:rounded-lg lg:border lg:border-gray-200 lg:shadow-sm"
    >
      <div className="flex items-center justify-between px-2 pt-2 lg:float-right">
        <Button variant="quiet" onClick={close} className="lg:hidden">
          <ArrowLeft className="size-5" /> Words
        </Button>
        <IconButton aria-label="Close" onClick={close} className="hidden lg:grid">
          <X className="size-5" />
        </IconButton>
      </div>
      <div className="p-4 pb-[max(1rem,env(safe-area-inset-bottom))] lg:p-5">
        {error ? (
          <ErrorNote>{error.message}</ErrorNote>
        ) : !term ? (
          <Spinner label="Loading the word…" />
        ) : editing ? (
          <EditWord
            key={term.id}
            term={term}
            onDirty={() => setDirty(true)}
            onSaved={() => {
              setDirty(false)
              onEdit(false)
            }}
            onCancel={stopEditing}
          />
        ) : (
          <ReadWord term={term} onEdit={() => onEdit(true)} />
        )}
      </div>
    </aside>
  )
}

function ReadWord({ term, onEdit }: { term: Term; onEdit: () => void }) {
  const decks = useDecks().data
  const edit = useEditTerm(term.id)
  return (
    <div className="space-y-5">
      <div>
        <h2 className="font-word text-4xl leading-tight font-semibold break-words">{term.word}</h2>
        {term.suspended && (
          <div className="mt-2 flex items-center gap-2 text-sm text-gray-600">
            <Pill tone="amber">suspended</Pill> Left out of reviews
          </div>
        )}
        {!term.suspended && <p className="mt-1 text-sm text-gray-600">{studyStatus(term)}</p>}
      </div>
      <SenseList term={term} />
      {term.notes && <p className="whitespace-pre-wrap text-gray-700">{term.notes}</p>}

      <ul className="space-y-1 border-t border-gray-200 pt-4 text-sm text-gray-600">
        {term.decks.map((link) => {
          const url = decks?.find((deck) => deck.id === link.id)?.source_url
          const label = link.card_no ? `${link.name}, card ${link.card_no}` : link.name
          return (
            <li key={link.id}>
              {url ? (
                <a
                  href={url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 py-1 hover:text-blue-700 hover:underline"
                >
                  {label} <ExternalLink className="size-3.5" aria-label="(opens the source deck)" />
                </a>
              ) : (
                label
              )}
            </li>
          )
        })}
        {term.edited_at && (
          <li>
            Edited{' '}
            {new Date(term.edited_at).toLocaleDateString(undefined, { dateStyle: 'medium' })}
          </li>
        )}
      </ul>

      {edit.error && <ErrorNote>{edit.error.message}</ErrorNote>}
      <div className="flex flex-wrap gap-2">
        <Button onClick={onEdit}>
          <Pencil className="size-4" /> Edit <Kbd>E</Kbd>
        </Button>
        <Button
          variant="secondary"
          disabled={edit.isPending}
          title="Suspended words are left out of reviews"
          onClick={() => edit.mutate({ suspended: !term.suspended })}
        >
          {term.suspended ? 'Bring back' : 'Suspend'}
        </Button>
      </div>
    </div>
  )
}

function studyStatus({ strength, due }: Term): string {
  if (!due) return 'New. You haven’t studied it yet.'
  if (strength === 'unchecked') return `Marked as known. First check ${shortDate(due)}.`
  const label = { weak: 'Weak', medium: 'Medium', strong: 'Strong', new: 'New' }[strength]
  return `${label}. Next review ${shortDate(due)}.`
}

function EditWord({
  term,
  onDirty,
  onSaved,
  onCancel,
}: {
  term: Term
  onDirty: () => void
  onSaved: () => void
  onCancel: () => void
}) {
  const edit = useEditTerm(term.id)
  return (
    <WordForm
      term={term}
      submitLabel="Save changes"
      saving={edit.isPending}
      error={edit.error?.message}
      onDirty={onDirty}
      onCancel={onCancel}
      onSubmit={({ word, notes, senses, removedSenseIds }) =>
        edit.mutate(
          { word, notes, senses, remove_sense_ids: removedSenseIds },
          { onSuccess: onSaved },
        )
      }
    />
  )
}
