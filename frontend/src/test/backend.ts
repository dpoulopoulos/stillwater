import { vi } from 'vitest'

/**
 * Put a backend with one fixed answer in the place of `fetch`. Return the mock, to read
 * the requests. The setup file removes the stub after each test.
 */
export function stubBackend(body: unknown, status = 200) {
  const backend = vi.fn<(request: Request) => Promise<Response>>(async () =>
    Response.json(body, { status }),
  )
  vi.stubGlobal('fetch', backend)
  return backend
}
