import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'

import type { UserPublic } from '@/api'
import { HomePage } from '@/components/home-page'
import { stubRoutes } from '@/test/backend'
import { renderWithQueryClient } from '@/test/render'

const ada: UserPublic = {
  id: '6f1c2a34-5b6d-4e7f-8a9b-0c1d2e3f4a5b',
  email: 'ada@example.com',
  name: 'Ada Lovelace',
}

test('the home page shows the name of the user', () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: [] } })
  renderWithQueryClient(<HomePage user={ada} />)

  expect(
    screen.getByRole('heading', { level: 1, name: 'Welcome, Ada Lovelace' }),
  ).toBeInTheDocument()
})

test('the home page shows the email of a user who has no name', () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: [] } })
  renderWithQueryClient(<HomePage user={{ ...ada, name: null }} />)

  expect(
    screen.getByRole('heading', { level: 1, name: 'Welcome, ada@example.com' }),
  ).toBeInTheDocument()
})

test('the home page shows the accounts of the user', async () => {
  const backend = stubRoutes({
    'GET /api/v1/accounts': {
      body: [
        {
          id: '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e',
          name: 'Everyday',
          type: 'current',
          currency: 'EUR',
          created_at: '2026-12-31T10:00:00Z',
          role: 'owner',
          opening_balance: 0,
          balance: 0,
        },
      ],
    },
  })

  renderWithQueryClient(<HomePage user={ada} />)

  expect(screen.getByRole('heading', { level: 2, name: 'Accounts' })).toBeInTheDocument()
  const list = await screen.findByRole('list', { name: 'Accounts' })
  expect(within(list).getByText('Everyday')).toBeInTheDocument()
  expect(new URL(backend.mock.calls[0][0].url).pathname).toBe('/api/v1/accounts')
})

test('the sign-out button sends a POST request to the sign-out route of the backend', async () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: [] } })
  renderWithQueryClient(<HomePage user={ada} />)
  // jsdom cannot load a new page, so the test stops the form and reads what it sends.
  const sent = vi.fn<(event: SubmitEvent) => void>((event) => event.preventDefault())
  document.addEventListener('submit', sent, { once: true })

  await userEvent.click(screen.getByRole('button', { name: 'Sign out' }))

  expect(sent).toHaveBeenCalledTimes(1)
  const form = sent.mock.calls[0][0].target as HTMLFormElement
  // The backend accepts only POST, and it answers with a redirect to the start page.
  // So the browser must send the request, as a form does.
  expect(form.method).toBe('post')
  expect(new URL(form.action).pathname).toBe('/api/auth/google/logout')
})
