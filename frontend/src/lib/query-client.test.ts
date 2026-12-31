import { afterEach, expect, test, vi } from 'vitest'

import { usersMeOptions } from '@/api/@tanstack/react-query.gen'
import { ApiError } from '@/lib/api-error'
import { queryClient, shouldRetry } from '@/lib/query-client'

afterEach(() => {
  vi.unstubAllGlobals()
  // The query client of the app is the same in each test. Empty its cache.
  queryClient.clear()
})

test('a query that the backend refuses is not tried again', () => {
  const refusal = new ApiError('Not authenticated', { status: 401 })

  expect(shouldRetry(0, refusal)).toBe(false)
})

test('a query that fails in the backend is tried three more times', () => {
  const failure = new ApiError('Internal Server Error', { status: 500 })

  expect(shouldRetry(0, failure)).toBe(true)
  expect(shouldRetry(2, failure)).toBe(true)
  expect(shouldRetry(3, failure)).toBe(false)
})

test('a query that gets no answer is tried again', () => {
  const failure = new ApiError('Failed to fetch', { status: undefined })

  expect(shouldRetry(0, failure)).toBe(true)
})

test('the query client of the app fails at once when the backend refuses', async () => {
  const backend = vi.fn(async () => Response.json({ detail: 'Not authenticated' }, { status: 401 }))
  vi.stubGlobal('fetch', backend)

  const query = queryClient.fetchQuery(usersMeOptions())

  // With more tries, the waits are longer than the time limit of the test.
  await expect(query).rejects.toMatchObject({ status: 401 })
  expect(backend).toHaveBeenCalledTimes(1)
})
