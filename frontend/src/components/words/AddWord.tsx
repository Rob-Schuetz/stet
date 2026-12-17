import { useState } from 'react'
import { WordForm } from './WordForm'
import { SenseList } from './SenseView'
import { Button, ErrorNote, Field, Input, Modal, Spinner } from '@/components/shared/ui'
import { ApiError } from '@/lib/api'
import { useDebounced } from '@/lib/hooks'
import { useAddMissingMeanings, useHealth, useLookup, type useAddTerm } from '@/lib/queries'
import { wordKey } from '@/lib/utils'
import type { Term } from '@/types'

/** Add a word. You type it and Claude fills in the entry, or you do it by hand.
 *  The request belongs to the page, so it carries on if this is closed. */
export function AddWord({
  add,
  initialWord,
  onClose,
  onOpen,
}: {
  add: ReturnType<typeof useAddTerm>
  initialWord: string
  onClose: () => void
  onOpen: (term: Term, edit?: boolean) => void
}) {
  const [word, setWord] = useState(initialWord)
  const [byHand, setByHand] = useState(false)
  const [dirty, setDirty] = useState(false)
  const claude = useHealth().data?.claude
  const added = add.data
  const lookup = useLookup(wordKey(useDebounced(word)))

  const refused = add.error instanceof ApiError ? add.error.detail : {}
  const found = refused.term ?? lookup.data?.term
  const existing = found && wordKey(found.word) === wordKey(word) ? found : null

  const submit = (text: string) => {
    setWord(text)
    if (text.trim()) add.mutate({ word: text })
  }
  const startOver = () => {
    add.reset()
    setWord('')
    setByHand(false)
    setDirty(false)
  }
  const close = () => {
    if (!dirty || added || confirm('Close without saving this word?')) onClose()
  }

  if (added) {
    return (
      <Modal title="Added" onClose={close}>
        <h3 className="mb-3 font-word text-3xl font-semibold">{added.word}</h3>
        <SenseList term={added} />
        <div className="mt-5 flex flex-wrap gap-2">
          <Button autoFocus onClick={startOver}>
            Add another word
          </Button>
          <Button variant="secondary" onClick={() => onOpen(added, true)}>
            Edit
          </Button>
        </div>
      </Modal>
    )
  }

  // By hand: either chosen, or the only way because Claude isn't connected.
  if (!existing && (byHand || claude === false)) {
    return (
      <Modal title="Add a word" onClose={close}>
        {claude === false && (
          <p className="mb-4 text-gray-600">
            Claude isn’t connected, so fill in the entry yourself. The README explains how to
            connect it.
          </p>
        )}
        <WordForm
          word={word}
          submitLabel="Add word"
          saving={add.isPending}
          error={add.error?.message}
          onDirty={() => setDirty(true)}
          onSubmit={(values) => {
            setWord(values.word)
            add.mutate({ word: values.word, notes: values.notes, sense: values.senses[0] })
          }}
          onCancel={close}
        />
      </Modal>
    )
  }

  return (
    <Modal title="Add a word" onClose={close}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault()
          if (!existing) submit(word)
        }}
      >
        <Field label="Word">
          <Input
            autoFocus
            required
            maxLength={80}
            autoCapitalize="none"
            autoComplete="off"
            className="h-14 font-word text-2xl"
            value={word}
            disabled={add.isPending}
            onChange={(e) => {
              setWord(e.target.value)
              add.reset()
            }}
          />
        </Field>

        {existing ? (
          <AlreadyHere term={existing} claude={claude === true} onOpen={onOpen} />
        ) : add.isPending ? (
          <div className="py-2">
            <Spinner label={`Claude is writing the entry for “${word.trim()}”…`} />
            <p className="mt-2 text-sm text-gray-600">
              You can close this and keep browsing while it works.
            </p>
          </div>
        ) : (
          <>
            {add.error && (
              <ErrorNote>
                <p>{add.error.message}</p>
                {refused.did_you_mean && (
                  <Button
                    variant="secondary"
                    className="mt-2"
                    onClick={() => submit(refused.did_you_mean!)}
                  >
                    Add “{refused.did_you_mean}” instead
                  </Button>
                )}
              </ErrorNote>
            )}
            <p className="text-gray-600">
              Claude fills in the meaning, synonyms and an example sentence.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button type="submit">{add.error ? 'Try again' : 'Add word'}</Button>
              <Button variant="quiet" onClick={() => setByHand(true)}>
                Fill it in myself
              </Button>
            </div>
          </>
        )}
      </form>
    </Modal>
  )
}

function AlreadyHere({
  term,
  claude,
  onOpen,
}: {
  term: Term
  claude: boolean
  onOpen: (term: Term, edit?: boolean) => void
}) {
  const missing = useAddMissingMeanings()
  const shown = missing.data ?? term
  const nothingAdded = missing.data && missing.data.senses.length === term.senses.length
  return (
    <div className="space-y-4">
      <p className="rounded-md bg-amber-50 p-3 text-amber-900">
        “{term.word}” is already in your words.
      </p>
      <SenseList term={shown} />
      {missing.isPending && <Spinner label="Claude is checking for other meanings…" />}
      {missing.error && <ErrorNote>{missing.error.message}</ErrorNote>}
      {nothingAdded && (
        <p className="text-gray-600">Claude found no other common meanings to add.</p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => onOpen(shown)}>Open word</Button>
        {claude && !missing.data && (
          <Button
            variant="secondary"
            disabled={missing.isPending}
            onClick={() => missing.mutate(term.id)}
          >
            Have Claude add missing meanings
          </Button>
        )}
        <Button variant="quiet" onClick={() => onOpen(shown, true)}>
          Add a meaning myself
        </Button>
      </div>
    </div>
  )
}
