import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Deck, Health, SenseInput, Term, TermPage, TermPatch } from '@/types'

const PAGE_SIZE = 50

export type TermFilters = { q: string; deck: string; pos: string; show: string; sort: string }

export function useHealth() {
  return useQuery({ queryKey: ['health'], queryFn: () => api.get<Health>('/api/health') })
}

export function useDecks() {
  return useQuery({ queryKey: ['decks'], queryFn: () => api.get<Deck[]>('/api/decks') })
}

export function useTerms(filters: TermFilters) {
  return useInfiniteQuery({
    queryKey: ['terms', filters],
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ limit: `${PAGE_SIZE}`, offset: `${pageParam}` })
      for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value)
      return api.get<TermPage>(`/api/terms?${params}`)
    },
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((sum, page) => sum + page.items.length, 0)
      return loaded < last.total ? loaded : undefined
    },
    placeholderData: keepPreviousData,
  })
}

export function useTerm(id: number | null) {
  return useQuery({
    queryKey: ['term', id],
    queryFn: () => api.get<Term>(`/api/terms/${id}`),
    enabled: id !== null,
  })
}

export function useLookup(word: string) {
  return useQuery({
    queryKey: ['lookup', word],
    queryFn: () =>
      api.get<{ term: Term | null }>(`/api/terms/lookup?${new URLSearchParams({ word })}`),
    enabled: word !== '',
  })
}

/** A change to a word. Refreshes every list that could show it. */
function useTermMutation<Input>(mutationFn: (input: Input) => Promise<Term>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: (term) => {
      client.setQueryData(['term', term.id], term)
      for (const key of ['terms', 'decks', 'lookup', 'health']) {
        void client.invalidateQueries({ queryKey: [key] })
      }
    },
  })
}

/** Without a sense, Claude fills in the entry. */
export function useAddTerm() {
  return useTermMutation((input: { word: string; notes?: string; sense?: SenseInput }) =>
    api.post<Term>('/api/terms', input),
  )
}

export function useEditTerm(id: number) {
  return useTermMutation((patch: TermPatch) => api.patch<Term>(`/api/terms/${id}`, patch))
}

export function useAddMissingMeanings() {
  return useTermMutation((id: number) => api.post<Term>(`/api/terms/${id}/meanings`))
}
