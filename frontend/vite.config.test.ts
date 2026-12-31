// @vitest-environment node
import { createServer as createBackend, type Server } from 'node:http'
import type { AddressInfo } from 'node:net'
import { fileURLToPath } from 'node:url'

import { createServer, resolveConfig, type ViteDevServer } from 'vite'
import { afterEach, expect, test, vi } from 'vitest'

const configFile = fileURLToPath(new URL('./vite.config.ts', import.meta.url))

let backend: Server | undefined
let vite: ViteDevServer | undefined

afterEach(async () => {
  vi.unstubAllEnvs()
  await vite?.close()
  vite = undefined
  await new Promise((resolve) => (backend ? backend.close(resolve) : resolve(undefined)))
  backend = undefined
})

/** Start a backend that answers each request with its own path. Return its address. */
async function startBackend(): Promise<string> {
  const server = createBackend((request, response) => {
    response.setHeader('Content-Type', 'application/json')
    response.end(JSON.stringify({ path: request.url }))
  })
  backend = server
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
  const { port } = server.address() as AddressInfo
  return `http://127.0.0.1:${port}`
}

/** Start the Vite dev server with the config of the app, on a free port. Return its address. */
async function startVite(): Promise<string> {
  const server = await createServer({
    configFile,
    logLevel: 'silent',
    server: { host: '127.0.0.1', port: 0, strictPort: false, watch: null },
    // The test asks for no page, so Vite does not need to search for the dependencies.
    optimizeDeps: { noDiscovery: true },
  })
  vite = server
  await server.listen()
  const { port } = server.httpServer!.address() as AddressInfo
  return `http://127.0.0.1:${port}`
}

test('the dev server sends a request for /api to the backend', async () => {
  vi.stubEnv('BACKEND_URL', await startBackend())
  const address = await startVite()

  const response = await fetch(`${address}/api/health`)

  expect(response.status).toBe(200)
  // The backend gets the full path, with /api.
  expect(await response.json()).toEqual({ path: '/api/health' })
})

test('the dev server does not send other requests to the backend', async () => {
  vi.stubEnv('BACKEND_URL', await startBackend())
  const address = await startVite()

  const response = await fetch(`${address}/apiary`)

  expect(response.headers.get('Content-Type')).not.toContain('application/json')
})

test('the backend is at port 8000 of this machine by default', async () => {
  vi.stubEnv('BACKEND_URL', undefined)

  const config = await resolveConfig({ configFile, logLevel: 'silent' }, 'serve')

  const rules = Object.values(config.server.proxy ?? {})
  expect(rules).toMatchObject([{ target: 'http://localhost:8000' }])
})

test('the dev server builds the styles with Tailwind CSS', async () => {
  const address = await startVite()

  // With `direct`, the Vite server gives the built CSS, not a JavaScript module.
  const response = await fetch(`${address}/src/index.css?direct`)

  expect(response.status).toBe(200)
  // Tailwind CSS puts its name at the top of the CSS that it builds.
  expect(await response.text()).toContain('tailwindcss v4')
})
