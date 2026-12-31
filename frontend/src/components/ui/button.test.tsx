import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'

import { Button } from '@/components/ui/button'

test('the button shows its text', () => {
  render(<Button>Save</Button>)

  expect(screen.getByRole('button', { name: 'Save' })).toBeInTheDocument()
})
