import { useState, type ReactNode } from 'react'
import { Check, Moon, Sun } from 'lucide-react'
import { BackupWarning } from '@/components/shared/BackupWarning'
import { Button, Card, ErrorNote, Field, Input, Select, Spinner } from '@/components/shared/ui'
import { useBackups, useSaveSettings, useStudySettings } from '@/lib/queries'
import { ACCENTS, useTheme } from '@/lib/theme'
import { cn, shortDate } from '@/lib/utils'
import type { StudySettings } from '@/types'

const RECALL_TARGETS = [0.8, 0.85, 0.9, 0.95]

export function SettingsPage() {
  const { data: settings, error } = useStudySettings()
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <Section title="Study">
        {error ? (
          <ErrorNote>{error.message}</ErrorNote>
        ) : settings ? (
          <StudyForm settings={settings} />
        ) : (
          <Spinner label="Loading settings…" />
        )}
      </Section>
      <Section title="Appearance">
        <Appearance />
      </Section>
      <Section title="Backups">
        <Backups />
      </Section>
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card className="p-5">
      <h2 className="mb-4 text-lg font-semibold">{title}</h2>
      {children}
    </Card>
  )
}

function Backups() {
  const { data: backups, error } = useBackups()
  if (error) return <ErrorNote>{error.message}</ErrorNote>
  if (!backups) return <Spinner label="Looking for backups…" />
  return (
    <div className="space-y-3">
      <BackupWarning />
      <p>
        {backups.last
          ? `Last backup: ${shortDate(backups.last)}. ${backups.kept} kept.`
          : 'No backup yet. The first is made a few minutes after the app starts.'}
      </p>
      <p className="text-sm text-gray-600">
        A backup is made each day the app runs, and test-restored before it’s kept. The files are in
        the <code>backups/daily</code> folder. The README explains how to restore one.
      </p>
    </div>
  )
}

function StudyForm({ settings }: { settings: StudySettings }) {
  const save = useSaveSettings()
  const [newWords, setNewWords] = useState(`${settings.new_words_per_day}`)
  const [cap, setCap] = useState(`${settings.session_cap}`)
  const [recall, setRecall] = useState(settings.recall_target)
  const targets = [...new Set([...RECALL_TARGETS, settings.recall_target])].sort()

  return (
    <form
      className="space-y-5"
      onChange={() => save.reset()}
      onSubmit={(event) => {
        event.preventDefault()
        save.mutate({
          new_words_per_day: Number(newWords),
          session_cap: Number(cap),
          recall_target: recall,
        })
      }}
    >
      <div>
        <Field label="New words a day">
          <Input
            type="number"
            required
            min={0}
            max={100}
            className="max-w-32"
            value={newWords}
            onChange={(e) => setNewWords(e.target.value)}
          />
        </Field>
        <p className="mt-1 text-sm text-gray-600">
          Expect several reviews a day later on for each new word. 0 pauses new words.
        </p>
      </div>
      <div>
        <Field label="Most words to study in a day">
          <Input
            type="number"
            required
            min={10}
            max={500}
            className="max-w-32"
            value={cap}
            onChange={(e) => setCap(e.target.value)}
          />
        </Field>
        <p className="mt-1 text-sm text-gray-600">
          If more are due, the rest wait for the next days. Second tries don’t count.
        </p>
      </div>
      <div>
        <Field label="Recall target">
          <Select
            className="max-w-32"
            value={recall}
            onChange={(e) => setRecall(Number(e.target.value))}
          >
            {targets.map((target) => (
              <option key={target} value={target}>
                {Math.round(target * 100)}%
              </option>
            ))}
          </Select>
        </Field>
        <p className="mt-1 text-sm text-gray-600">
          How likely you are to remember a word when it comes up. Higher means more reviews. A
          change applies to each word from its next review.
        </p>
      </div>
      {save.error && <ErrorNote>{save.error.message}</ErrorNote>}
      <Button type="submit" disabled={save.isPending}>
        {save.isSuccess ? 'Saved' : 'Save'}
      </Button>
    </form>
  )
}

function Appearance() {
  const { dark, setDark, accent, setAccent } = useTheme()
  return (
    <div className="space-y-5">
      <div className="flex max-w-xs gap-1" role="group" aria-label="Theme">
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
      <div className="flex max-w-xs justify-between" role="group" aria-label="Accent color">
        {ACCENTS.map(({ name, value }) => (
          <button
            key={value}
            type="button"
            onClick={() => setAccent(value)}
            style={{ background: value }}
            className="grid size-10 place-items-center rounded-full text-on-accent"
            aria-label={name}
            aria-pressed={accent === value}
          >
            {accent === value && <Check className="size-5" strokeWidth={3} />}
          </button>
        ))}
      </div>
    </div>
  )
}
