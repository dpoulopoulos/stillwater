import { expect, test } from 'vitest'

import { stubRoutes } from '@/test/backend'

test('the backend with routes gives the answer of the route of a request', async () => {
  const backend = stubRoutes({
    'GET /api/v1/accounts': { body: [] },
    'POST /api/v1/accounts': { body: { detail: 'Not signed in' }, status: 401 },
  })

  const list = await fetch(new Request('http://localhost/api/v1/accounts'))
  const refusal = await fetch(new Request('http://localhost/api/v1/accounts', { method: 'POST' }))

  expect(list.status).toBe(200)
  expect(await list.json()).toEqual([])
  expect(refusal.status).toBe(401)
  expect(await refusal.json()).toEqual({ detail: 'Not signed in' })
  expect(backend).toHaveBeenCalledTimes(2)
})

test('the backend with routes makes a new answer for each request to a route with a function', async () => {
  const names = ['Cash']
  stubRoutes({ 'GET /api/v1/accounts': () => ({ body: [...names] }) })

  const first = await fetch(new Request('http://localhost/api/v1/accounts'))
  names.push('Savings')
  const second = await fetch(new Request('http://localhost/api/v1/accounts'))

  expect(await first.json()).toEqual(['Cash'])
  expect(await second.json()).toEqual(['Cash', 'Savings'])
})

test('the backend with routes answers 404 for a route that is not in the list', async () => {
  stubRoutes({})

  const response = await fetch(new Request('http://localhost/api/v1/me'))

  expect(response.status).toBe(404)
})

test('the backend with routes gives an answer with no body', async () => {
  stubRoutes({ 'DELETE /api/v1/accounts/1': { status: 204 } })

  const response = await fetch(
    new Request('http://localhost/api/v1/accounts/1', { method: 'DELETE' }),
  )

  expect(response.status).toBe(204)
  expect(await response.text()).toBe('')
})
