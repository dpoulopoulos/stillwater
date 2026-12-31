import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'

import { SignInScreen } from '@/components/sign-in-screen'

test('the sign-in screen shows the name of the app', () => {
  render(<SignInScreen />)

  expect(screen.getByRole('heading', { level: 1, name: 'Stillwater' })).toBeInTheDocument()
})

test('the sign-in screen tells what the app does', () => {
  render(<SignInScreen />)

  expect(screen.getByText(/a personal finance manager/)).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 2, name: 'Budgets and goals' })).toBeInTheDocument()
})

test('the sign-in screen tells what the sign-in does', () => {
  render(<SignInScreen />)

  expect(screen.getByText('Your first sign-in makes your account.')).toBeInTheDocument()
})

test('the sign-in screen has a card with a title for the sign-in', () => {
  render(<SignInScreen />)

  expect(screen.getByRole('region', { name: 'Sign in to Stillwater' })).toBeInTheDocument()
})

test('the sign-in screen has one link, which sends the browser to the sign-in of Google', () => {
  render(<SignInScreen />)

  // A link, not a button with a request: the backend answers with a redirect to Google,
  // and only the browser can follow it.
  const link = screen.getByRole('link', { name: 'Continue with Google' })
  expect(link).toHaveAttribute('href', '/api/auth/google/login')
  expect(screen.getAllByRole('link')).toHaveLength(1)
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})
