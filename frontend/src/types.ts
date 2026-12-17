export const PARTS_OF_SPEECH = [
  'noun',
  'verb',
  'adjective',
  'adverb',
  'preposition',
  'conjunction',
  'interjection',
  'phrase',
] as const

export type Example = { text: string; origin: 'original' | 'generated' | 'added' }

export type Sense = {
  id: number
  pos: string
  definition: string
  synonyms: string[]
  antonyms: string[]
  examples: Example[]
  origin: 'seed' | 'generated' | 'added'
}

export type Term = {
  id: number
  word: string
  notes: string
  origin: 'seed' | 'added'
  suspended: boolean
  strength: 'new' | 'weak' | 'medium' | 'strong'
  created_at: string
  edited_at: string | null
  senses: Sense[]
  decks: { id: number; name: string; card_no: number | null }[]
}

export type TermPage = { total: number; items: Term[] }

export type Deck = { id: number; name: string; source_url: string | null; words: number }

export type Health = { status: string; words: number; claude: boolean }

/** What the API expects for a meaning. Without an id, it is a new one. */
export type SenseInput = {
  id?: number
  pos: string
  definition: string
  synonyms: string[]
  antonyms: string[]
  examples: string[]
}

export type TermPatch = {
  word?: string
  notes?: string
  suspended?: boolean
  senses?: SenseInput[]
  remove_sense_ids?: number[]
}
