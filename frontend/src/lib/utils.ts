import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

/** "a, b; c" -> ["a", "b", "c"] */
export function splitList(text: string): string[] {
  return text
    .split(/[,;\n]/)
    .map((item) => item.trim())
    .filter(Boolean)
}

/** The form used to tell whether two spellings are the same word: no case,
 *  accents or extra spaces. Mirrors word_key() in the back end. */
export function wordKey(word: string): string {
  return word
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase()
}

export function count(n: number, noun: string): string {
  return `${n.toLocaleString()} ${noun}${n === 1 ? '' : 's'}`
}

/** "Dec 20" from either a date ("2026-12-20") or a moment. */
export function shortDate(value: string): string {
  const date = value.length === 10 ? new Date(`${value}T12:00`) : new Date(value)
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}
