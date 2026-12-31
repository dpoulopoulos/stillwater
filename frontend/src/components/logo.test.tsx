import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'

import { Logo } from '@/components/logo'

test('the logo shows the name of the app', () => {
  render(<Logo />)

  expect(screen.getByText('Stillwater')).toBeInTheDocument()
})

test('the mark of the logo is a picture that a screen reader does not read', () => {
  const { container } = render(<Logo />)

  // The name is next to the mark, so the mark adds no information.
  expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
})
