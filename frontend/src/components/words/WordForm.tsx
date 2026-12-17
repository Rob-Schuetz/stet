import { useId, useState } from 'react'
import { Plus, Trash2 } from 'lucide-react'
import { Button, ErrorNote, Field, Input, Kbd, Select, Textarea } from '@/components/shared/ui'
import { splitList } from '@/lib/utils'
import { PARTS_OF_SPEECH, type SenseInput, type Term } from '@/types'

type SenseDraft = {
  key: string
  id?: number
  removable: boolean
  pos: string
  definition: string
  synonyms: string
  antonyms: string
  examples: string[]
}

export type WordFormValues = {
  word: string
  notes: string
  senses: SenseInput[]
  removedSenseIds: number[]
}

const blankSense = (): SenseDraft => ({
  key: `new-${Math.random()}`,
  removable: true,
  pos: '',
  definition: '',
  synonyms: '',
  antonyms: '',
  examples: [''],
})

function draftSenses(term?: Term): SenseDraft[] {
  if (!term) return [blankSense()]
  return term.senses.map((sense) => ({
    key: `${sense.id}`,
    id: sense.id,
    removable: sense.origin !== 'seed',
    pos: sense.pos,
    definition: sense.definition,
    synonyms: sense.synonyms.join(', '),
    antonyms: sense.antonyms.join(', '),
    examples: sense.examples.length ? sense.examples.map((e) => e.text) : [''],
  }))
}

/** Fill in or edit a word by hand. Pass `term` to edit an existing one. */
export function WordForm({
  term,
  word: initialWord = '',
  submitLabel,
  saving,
  error,
  onSubmit,
  onCancel,
  onDirty,
}: {
  term?: Term
  word?: string
  submitLabel: string
  saving: boolean
  error?: string
  onSubmit: (values: WordFormValues) => void
  onCancel: () => void
  onDirty?: () => void
}) {
  const formId = useId()
  const [word, setWord] = useState(term?.word ?? initialWord)
  const [notes, setNotes] = useState(term?.notes ?? '')
  const [senses, setSenses] = useState(() => draftSenses(term))

  const change = (key: string, patch: Partial<SenseDraft>) =>
    setSenses((all) => all.map((s) => (s.key === key ? { ...s, ...patch } : s)))

  const submit = () => {
    const kept = new Set(senses.map((s) => s.id))
    onSubmit({
      word,
      notes,
      senses: senses.map((s) => ({
        ...(s.id === undefined ? {} : { id: s.id }),
        pos: s.pos,
        definition: s.definition,
        synonyms: splitList(s.synonyms),
        antonyms: splitList(s.antonyms),
        examples: s.examples.filter((text) => text.trim()),
      })),
      removedSenseIds: term?.senses.map((s) => s.id).filter((id) => !kept.has(id)) ?? [],
    })
  }

  return (
    <form
      id={formId}
      className="space-y-4"
      onChange={onDirty}
      onSubmit={(event) => {
        event.preventDefault()
        submit()
      }}
      onKeyDown={(event) => {
        if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
          event.currentTarget.requestSubmit()
        }
      }}
    >
      <Field label="Word">
        <Input
          required
          maxLength={80}
          autoFocus={!initialWord}
          autoCapitalize="none"
          value={word}
          onChange={(e) => setWord(e.target.value)}
        />
      </Field>

      {senses.map((sense, i) => (
        <fieldset key={sense.key} className="space-y-3 border-t border-gray-200 pt-4">
          <div className="flex items-center justify-between">
            <legend className="float-left font-semibold">
              {senses.length > 1 ? `Meaning ${i + 1}` : 'Meaning'}
            </legend>
            {sense.removable && senses.length > 1 && (
              <Button
                variant="quiet"
                onClick={() => {
                  setSenses((all) => all.filter((s) => s.key !== sense.key))
                  onDirty?.()
                }}
              >
                <Trash2 className="size-4" /> Remove
              </Button>
            )}
          </div>
          <Field label="Part of speech">
            <Select
              required
              value={sense.pos}
              onChange={(e) => change(sense.key, { pos: e.target.value })}
            >
              <option value="" disabled>
                Choose one
              </option>
              {PARTS_OF_SPEECH.map((pos) => (
                <option key={pos}>{pos}</option>
              ))}
            </Select>
          </Field>
          <Field label="Definition">
            <Textarea
              required
              maxLength={1000}
              value={sense.definition}
              onChange={(e) => change(sense.key, { definition: e.target.value })}
            />
          </Field>
          <Field label="Synonyms" hint="optional, separated by commas">
            <Input
              autoCapitalize="none"
              value={sense.synonyms}
              onChange={(e) => change(sense.key, { synonyms: e.target.value })}
            />
          </Field>
          <Field label="Antonyms" hint="optional, separated by commas">
            <Input
              autoCapitalize="none"
              value={sense.antonyms}
              onChange={(e) => change(sense.key, { antonyms: e.target.value })}
            />
          </Field>
          {sense.examples.map((text, n) => (
            <Field
              key={n}
              label={sense.examples.length > 1 ? `Example sentence ${n + 1}` : 'Example sentence'}
              hint="optional"
            >
              <Textarea
                maxLength={1000}
                value={text}
                onChange={(e) =>
                  change(sense.key, {
                    examples: sense.examples.map((old, m) => (m === n ? e.target.value : old)),
                  })
                }
              />
            </Field>
          ))}
          <Button
            variant="quiet"
            className="-ml-3"
            onClick={() => change(sense.key, { examples: [...sense.examples, ''] })}
          >
            <Plus className="size-4" /> Add a sentence
          </Button>
        </fieldset>
      ))}

      {term && (
        <Button
          variant="secondary"
          onClick={() => {
            setSenses((all) => [...all, blankSense()])
            onDirty?.()
          }}
        >
          <Plus className="size-4" /> Add a meaning
        </Button>
      )}

      <div className="border-t border-gray-200 pt-4">
        <Field label="Notes" hint="optional">
          <Textarea maxLength={5000} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </Field>
      </div>

      {error && <ErrorNote>{error}</ErrorNote>}
      <div className="sticky bottom-0 flex gap-2 border-t border-gray-200 bg-white py-3">
        <Button type="submit" disabled={saving}>
          {saving ? 'Saving…' : submitLabel} <Kbd>⌘ Enter</Kbd>
        </Button>
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  )
}
