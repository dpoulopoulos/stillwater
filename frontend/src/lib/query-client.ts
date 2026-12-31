import { QueryClient } from '@tanstack/react-query'

import type { ApiError } from '@/lib/api-error'
// The rule below reads the status code, and only an `ApiError` has it.
import '@/lib/api-error'

/** How many times the app tries a failed query again. TanStack Query has the same default. */
const MAX_RETRIES = 3

/**
 * Tell if the app must try a failed query again. `failureCount` is the number of tries that
 * failed before this one.
 */
export function shouldRetry(failureCount: number, error: ApiError): boolean {
  // A 4xx status is a refusal, for example 401 when nobody is signed in. The same request
  // gets the same answer, and each new try has a longer wait. So the screen must show
  // the failure at once.
  const refused = error.status !== undefined && error.status >= 400 && error.status < 500
  return !refused && failureCount < MAX_RETRIES
}

/** The one query client of the app. It keeps the loaded data in its cache. */
export const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: shouldRetry } },
})
