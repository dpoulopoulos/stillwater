import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'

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
