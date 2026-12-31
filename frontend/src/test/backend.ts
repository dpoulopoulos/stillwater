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

/**
 * One answer of the backend: the body and the status code. The status is 200 by default.
 * An answer with no `body` has no body, as a 204 of the backend.
 */
type Answer = { body?: unknown; status?: number }

/**
 * Put a backend with one answer for each route in the place of `fetch`. The key of a route is
 * its method and its path, for example `GET /api/v1/accounts`. A function gives a new answer
 * for each request, so the answer of a route can change during a test. A route that is not
 * in the list answers 404. Return the mock, to read the requests.
 */
export function stubRoutes(routes: Record<string, Answer | ((request: Request) => Answer)>) {
  const backend = vi.fn<(request: Request) => Promise<Response>>(async (request) => {
    const route = routes[`${request.method} ${new URL(request.url).pathname}`]
    if (route === undefined) return Response.json({ detail: 'Not Found' }, { status: 404 })
    const { body, status = 200 } = typeof route === 'function' ? route(request) : route
    if (body === undefined) return new Response(null, { status })
    return Response.json(body, { status })
  })
  vi.stubGlobal('fetch', backend)
  return backend
}
