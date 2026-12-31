import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'

import App from './App'

test('the page shows the name of the app', () => {
  render(<App />)

  expect(screen.getByRole('heading', { level: 1, name: 'Stillwater' })).toBeInTheDocument()
})
