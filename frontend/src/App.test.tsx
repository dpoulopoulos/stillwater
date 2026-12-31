import { screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'

import App from '@/App'
import { stubBackend, stubRoutes } from '@/test/backend'
import { renderWithQueryClient } from '@/test/render'

const ada = {
  id: '6f1c2a34-5b6d-4e7f-8a9b-0c1d2e3f4a5b',
  email: 'ada@example.com',
  name: 'Ada Lovelace',
}

/** Put a backend for a signed-in person with no accounts in the place of `fetch`. */
function stubSignedIn() {
  return stubRoutes({
    'GET /api/v1/me': { body: ada },
    'GET /api/v1/accounts': { body: [] },
  })
}

test('the app asks the backend for the signed-in user at the start', async () => {
  const backend = stubSignedIn()

  renderWithQueryClient(<App />)

  await screen.findByRole('heading', { level: 1 })
  // The first request tells who the person is. The home page sends the others.
  expect(new URL(backend.mock.calls[0][0].url).pathname).toBe('/api/v1/me')
})

test('the app shows a loading state while the request runs', async () => {
  stubSignedIn()

  renderWithQueryClient(<App />)

  expect(screen.getByRole('status')).toHaveTextContent('Loading…')
  // The loading state goes away when the answer comes. The home page then loads its own data.
  await screen.findByRole('heading', { level: 1 })
  expect(screen.queryByText('Loading…')).not.toBeInTheDocument()
})

test('the app shows the sign-in screen when nobody is signed in', async () => {
  stubBackend({ detail: 'Not signed in' }, 401)

  renderWithQueryClient(<App />)

  const link = await screen.findByRole('link', { name: 'Continue with Google' })
  expect(link).toHaveAttribute('href', '/api/auth/google/login')
  // A person who is not signed in did nothing wrong, so the screen shows no error.
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('the app shows the name of the signed-in user', async () => {
  stubSignedIn()

  renderWithQueryClient(<App />)

  expect(
    await screen.findByRole('heading', { level: 1, name: 'Welcome, Ada Lovelace' }),
  ).toBeInTheDocument()
  // The home page shows the accounts of the person. This person has none.
  expect(await screen.findByText('You have no accounts.')).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Continue with Google' })).not.toBeInTheDocument()
})

test('the app shows an error message when the backend does not answer', async () => {
  vi.stubGlobal('fetch', async () => {
    throw new TypeError('Failed to fetch')
  })

  renderWithQueryClient(<App />)

  expect(await screen.findByRole('alert')).toHaveTextContent('The server does not answer.')
  // The person is possibly signed in, so the screen does not ask for a sign-in.
  expect(screen.queryByRole('link', { name: 'Continue with Google' })).not.toBeInTheDocument()
})

test('the app shows an error message when the backend fails', async () => {
  stubBackend({ detail: 'Internal Server Error' }, 500)

  renderWithQueryClient(<App />)

  expect(await screen.findByRole('alert')).toHaveTextContent('The server does not answer.')
})

test('the app shows the reason when the backend refuses the signed-in person', async () => {
  stubBackend({ detail: 'The sign-in gave no verified email address.' }, 403)

  renderWithQueryClient(<App />)

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'The sign-in gave no verified email address.',
  )
})
