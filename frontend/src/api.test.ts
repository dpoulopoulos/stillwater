import { afterEach, expect, expectTypeOf, test, vi } from 'vitest'

import { meApiV1MeGet, type UserPublic } from '@/api'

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

  const { data } = await meApiV1MeGet()

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('GET')
  expect(new URL(request.url).pathname).toBe('/api/v1/me')
  expect(data).toEqual(user)
  // The type of the answer comes from the schema.
  expectTypeOf(data).toEqualTypeOf<UserPublic | undefined>()
})

test('the client gives no user when nobody is signed in', async () => {
  stubBackend({ detail: 'Not authenticated' }, 401)

  const { data, response } = await meApiV1MeGet()

  expect(data).toBeUndefined()
  expect(response?.status).toBe(401)
})
