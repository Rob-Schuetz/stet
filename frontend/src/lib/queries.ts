import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { api } from '@/lib/api'
import type {
  AddAgain,
  AnswerInput,
  Backups,
  Deck,
  Feedback,
  Health,
  Hint,
  NearMiss,
  SenseInput,
  Session,
  SortBatch,
  Stats,
  StudyRequest,
  StudySettings,
  Term,
  TermPage,
  TermPatch,
  Today,
} from '@/types'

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

/** After a word changed: store it, and refresh everything that could show it. */
function useTermChanged() {
  const client = useQueryClient()
  return (term: Term) => {
    client.setQueryData(['term', term.id], term)
    for (const key of ['terms', 'decks', 'lookup', 'health', 'today', 'triage']) {
      void client.invalidateQueries({ queryKey: [key] })
    }
  }
}

function useTermMutation<Input>(mutationFn: (input: Input) => Promise<Term>) {
  return useMutation({ mutationFn, onSuccess: useTermChanged() })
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

/** "Add anyway", for a word that is already here. */
export function useAddAgain() {
  const changed = useTermChanged()
  return useMutation({
    mutationFn: (id: number) => api.post<AddAgain>(`/api/terms/${id}/add-again`),
    onSuccess: (result) => changed(result.term),
  })
}

export function useToday() {
  return useQuery({
    queryKey: ['today'],
    queryFn: () => api.get<Today>('/api/today'),
    staleTime: 0,
  })
}

/** A session's questions: today's review, or a number of words from the Study
 *  screen. Fetched once per visit. */
export function useSession(request?: StudyRequest, enabled = true) {
  return useQuery({
    queryKey: ['session', request],
    queryFn: () => api.post<Session>('/api/sessions', request),
    enabled,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnMount: 'always',
    refetchOnReconnect: false,
  })
}

export function useMatch() {
  return useMutation({
    mutationFn: (pair: { question_id: string; choice: number; response_ms?: number }) =>
      api.post<{ correct: boolean }>('/api/matches', pair),
  })
}

export function useAnswer() {
  return useMutation({
    mutationFn: (answer: AnswerInput) => api.post<Feedback | NearMiss>('/api/answers', answer),
  })
}

export function useOverride() {
  return useMutation({
    mutationFn: (answerId: number) =>
      api.post<{ next_review: string | null }>(`/api/answers/${answerId}/override`),
  })
}

export function useHint() {
  return useMutation({
    mutationFn: (questionId: string) => api.post<Hint>(`/api/questions/${questionId}/hint`),
  })
}

export function useSortBatch() {
  return useQuery({
    queryKey: ['triage'],
    queryFn: () => api.get<SortBatch>('/api/triage'),
    staleTime: Infinity,
    refetchOnMount: 'always',
  })
}

export function useSaveSort() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (choices: { term_id: number; known: boolean | null }[]) =>
      api.post<SortBatch>('/api/triage', { choices }),
    onSuccess: (next) => {
      client.setQueryData(['triage'], next)
      for (const key of ['terms', 'term', 'today']) {
        void client.invalidateQueries({ queryKey: [key] })
      }
    },
  })
}

export function useStudySettings() {
  return useQuery({
    queryKey: ['settings'],
    queryFn: () => api.get<StudySettings>('/api/settings'),
  })
}

export function useSaveSettings() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (patch: Partial<StudySettings>) => api.patch<StudySettings>('/api/settings', patch),
    onSuccess: (saved) => client.setQueryData(['settings'], saved),
  })
}

export function useStats() {
  return useQuery({
    queryKey: ['stats'],
    queryFn: () => api.get<Stats>('/api/stats'),
    staleTime: 0,
  })
}

export function useBackups() {
  return useQuery({
    queryKey: ['backups'],
    queryFn: () => api.get<Backups>('/api/backups'),
    staleTime: 0,
  })
}
