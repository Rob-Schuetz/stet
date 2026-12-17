import type { Term } from '@/types'

type ErrorDetail = {
  message?: string
  /** The word that is already here, when adding or renaming clashes with it. */
  term?: Term
  /** The right spelling, when Claude thinks the word is misspelled. */
  did_you_mean?: string | null
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public detail: ErrorDetail = {},
  ) {
    super(message)
  }
}

function toError(status: number, body: unknown): ApiError {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return new ApiError(status, detail)
  if (Array.isArray(detail)) {
    const first = detail[0] as { loc?: (string | number)[]; msg?: string } | undefined
    const field = first?.loc?.filter((part) => typeof part === 'string').at(-1)
    return new ApiError(status, `${field ?? 'Entry'}: ${first?.msg ?? 'not valid'}`)
  }
  if (detail && typeof detail === 'object') {
    const known = detail as ErrorDetail
    return new ApiError(status, known.message ?? 'Something went wrong', known)
  }
  return new ApiError(status, `The app server answered with an error (${status})`)
}

async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'Can’t reach Stet. Check that it’s running and you’re on home Wi-Fi.')
  }
  if (!response.ok) throw toError(response.status, await response.json().catch(() => null))
  return response.json() as Promise<T>
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) => request<T>(path, 'POST', body),
  patch: <T>(path: string, body: unknown) => request<T>(path, 'PATCH', body),
}
