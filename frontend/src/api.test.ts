import { type DefaultError, QueryClient } from '@tanstack/react-query'
import { afterEach, expect, expectTypeOf, test, vi } from 'vitest'

import { usersMe, type UserPublic } from '@/api'
import { usersMeOptions } from '@/api/@tanstack/react-query.gen'
import { ApiError } from '@/lib/api-error'

afterEach(() => {
  vi.unstubAllGlobals()
})

/** Put a backend with one fixed answer in the place of `fetch`. Return the mock, to read the requests. */
function stubBackend(body: unknown, status = 200) {
  const backend = vi.fn<(request: Request) => Promise<Response>>(async () =>
    Response.json(body, { status }),
  )
  vi.stubGlobal('fetch', backend)
  return backend
}

test('the client asks the backend for the signed-in user', async () => {
  const user: UserPublic = { email: 'ada@example.com', name: 'Ada' }
  const backend = stubBackend(user)

  const { data } = await usersMe()

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('GET')
  expect(new URL(request.url).pathname).toBe('/api/v1/me')
  expect(data).toEqual(user)
  // The type of the answer comes from the schema.
  expectTypeOf(data).toEqualTypeOf<UserPublic | undefined>()
})

test('the client gives no user when nobody is signed in', async () => {
  const refusal = { detail: 'Not authenticated' }
  stubBackend(refusal, 401)

  const { data, error, response } = await usersMe()

  expect(data).toBeUndefined()
  expect(response?.status).toBe(401)
  // A call that does not throw gives the body of the answer, as its type tells.
  expect(error).toEqual(refusal)
})

test('the query options of a route load its data', async () => {
  const user: UserPublic = { email: 'ada@example.com', name: 'Ada' }
  const backend = stubBackend(user)

  const data = await new QueryClient().fetchQuery(usersMeOptions())

  expect(new URL(backend.mock.calls[0][0].url).pathname).toBe('/api/v1/me')
  expect(data).toEqual(user)
  expectTypeOf(data).toEqualTypeOf<UserPublic>()
})

test('the query options of a route fail with an API error when the backend refuses', async () => {
  const refusal = { detail: 'Not authenticated' }
  stubBackend(refusal, 401)

  const query = new QueryClient().fetchQuery(usersMeOptions())

  await expect(query).rejects.toBeInstanceOf(ApiError)
  await expect(query).rejects.toMatchObject({
    message: 'Not authenticated',
    status: 401,
    body: refusal,
  })
  // A component reads the error of a query with this type.
  expectTypeOf<DefaultError>().toEqualTypeOf<ApiError>()
})

test('the API error keeps the text of an answer that is not JSON', async () => {
  const page = '<h1>Bad Gateway</h1>'
  vi.stubGlobal('fetch', async () => new Response(page, { status: 502 }))

  const query = new QueryClient().fetchQuery(usersMeOptions())

  await expect(query).rejects.toBeInstanceOf(ApiError)
  await expect(query).rejects.toMatchObject({
    message: 'The request failed with status 502.',
    status: 502,
    body: page,
  })
})

test('the API error has no status when no answer comes', async () => {
  const failure = new TypeError('Failed to fetch')
  vi.stubGlobal('fetch', async () => {
    throw failure
  })

  const query = new QueryClient().fetchQuery(usersMeOptions())

  await expect(query).rejects.toBeInstanceOf(ApiError)
  await expect(query).rejects.toMatchObject({
    message: 'Failed to fetch',
    status: undefined,
    cause: failure,
  })
})
