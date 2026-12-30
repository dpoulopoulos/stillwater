import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test } from 'vitest'

import App from './App'

test('the counter adds one for each click', async () => {
  const user = userEvent.setup()
  render(<App />)

  const counter = screen.getByRole('button', { name: 'Count is 0' })
  await user.click(counter)

  expect(counter).toHaveTextContent('Count is 1')
})
