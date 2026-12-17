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
  strength: 'new' | 'unchecked' | 'weak' | 'medium' | 'strong'
  due: string | null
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

export type AddAgain = {
  term: Term
  moved_to_front: boolean
  meanings_added: number
  problem: string | null
}

export type Today = {
  due: number
  new: number
  done: number
  postponed: number
  new_words_paused: boolean
  due_tomorrow: number
  streak: number
  unsorted: number
}

export type Question = {
  id: string
  mode: 'choose_meaning' | 'choose_word' | 'type_word' | 'choose_synonym'
  prompt: string
  pos: string
  options: string[]
  /** Typed questions: an example with the word blanked out. */
  sentence: string | null
}

/** Words to pair with meanings. Each word's id is its question's id. */
export type MatchBoard = { words: { id: string; word: string }[]; meanings: string[] }

export type Session = { questions: Question[]; boards: MatchBoard[] }

/** What to pull for the Study screen. Without a deck, every word. */
export type StudyRequest = {
  count: number
  deck_id?: number
  mode: StudyMode
  /** Matching: pairs at a time. */
  pairs?: number
}

export type StudyMode = 'mixed' | Question['mode'] | 'match'

/** Leave out both `choice` and `text` for "don't know". */
export type AnswerInput = {
  question_id: string
  choice?: number
  text?: string
  response_ms?: number
}

export type Feedback = {
  result: 'correct' | 'wrong'
  answer_id: number
  message: string | null
  term: Term
  sense_id: number
  right_choice: number | null
  confused_with: { word: string; definition: string } | null
  next_review: string | null
  again: Question | null
}

export type NearMiss = { result: 'near_miss'; message: string }

export type Hint = { first_letter: string; letters: number }

export type SortBatch = {
  remaining: number
  words: { id: number; word: string; meanings: string[] }[]
}

export type StudySettings = {
  new_words_per_day: number
  recall_target: number
  session_cap: number
  pairs_per_match: number
}

export type ForecastDay = { day: string; reviews: number; new: number }

export type Stats = {
  words: Record<'new' | 'unchecked' | 'weak' | 'medium' | 'strong' | 'suspended', number>
  recall: { days: number; remembered: number; asked: number; target: number }
  forecast: ForecastDay[]
  most_missed: {
    term_id: number
    word: string
    definition: string
    days_missed: number
    days_studied: number
  }[]
}

export type Backups = { last: string | null; kept: number; overdue: boolean }
