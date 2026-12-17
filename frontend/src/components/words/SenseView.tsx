import { Pill } from '@/components/shared/ui'
import type { Sense, Term } from '@/types'

function SenseView({ sense, number }: { sense: Sense; number?: number }) {
  return (
    <li className="space-y-2">
      <p className="text-lg leading-snug">
        {number && <span className="mr-1.5 font-semibold">{number}.</span>}
        <span className="mr-1.5 font-word text-gray-600 italic">{sense.pos}</span>
        {sense.definition}
        {sense.origin !== 'seed' && (
          <span className="ml-2 align-middle">
            <Pill>{sense.origin === 'generated' ? 'written by Claude' : 'added by you'}</Pill>
          </span>
        )}
      </p>
      {sense.examples.map((example) => (
        <p key={example.text} className="border-l-2 border-gray-300 pl-3 font-word text-gray-700">
          {example.text}
          {example.origin !== 'original' && example.origin !== sense.origin && (
            <span className="ml-2 align-middle font-sans">
              <Pill>{example.origin === 'generated' ? 'generated' : 'added by you'}</Pill>
            </span>
          )}
        </p>
      ))}
      <WordList label="Synonyms" words={sense.synonyms} />
      <WordList label="Antonyms" words={sense.antonyms} />
    </li>
  )
}

function WordList({ label, words }: { label: string; words: string[] }) {
  if (!words.length) return null
  return (
    <p>
      <span className="text-gray-600">{label}:</span> {words.join(', ')}
    </p>
  )
}

export function SenseList({ term }: { term: Term }) {
  return (
    <ol className="space-y-5">
      {term.senses.map((sense, i) => (
        <SenseView key={sense.id} sense={sense} number={term.senses.length > 1 ? i + 1 : undefined} />
      ))}
    </ol>
  )
}
