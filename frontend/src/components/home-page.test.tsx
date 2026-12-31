import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'

import type { UserPublic } from '@/api'
import { HomePage } from '@/components/home-page'

const ada: UserPublic = {
  id: '6f1c2a34-5b6d-4e7f-8a9b-0c1d2e3f4a5b',
  email: 'ada@example.com',
  name: 'Ada Lovelace',
}

test('the home page shows the name of the user', () => {
  render(<HomePage user={ada} />)

  expect(
    screen.getByRole('heading', { level: 1, name: 'Welcome, Ada Lovelace' }),
  ).toBeInTheDocument()
})

test('the home page shows the email of a user who has no name', () => {
  render(<HomePage user={{ ...ada, name: null }} />)

  expect(
    screen.getByRole('heading', { level: 1, name: 'Welcome, ada@example.com' }),
  ).toBeInTheDocument()
})

test('the sign-out button sends a POST request to the sign-out route of the backend', async () => {
  render(<HomePage user={ada} />)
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
