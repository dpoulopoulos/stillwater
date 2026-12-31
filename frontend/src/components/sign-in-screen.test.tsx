import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'

import { SignInScreen } from '@/components/sign-in-screen'

test('the sign-in screen shows the name of the app', () => {
  render(<SignInScreen />)

  expect(screen.getByRole('heading', { level: 1, name: 'Stillwater' })).toBeInTheDocument()
})

test('the sign-in screen has one link, which sends the browser to the sign-in of Google', () => {
  render(<SignInScreen />)

  // A link, not a button with a request: the backend answers with a redirect to Google,
  // and only the browser can follow it.
  const link = screen.getByRole('link', { name: 'Sign in with Google' })
  expect(link).toHaveAttribute('href', '/api/auth/google/login')
  expect(screen.getAllByRole('link')).toHaveLength(1)
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})
