import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Vitest runs without globals, so Testing Library cannot register its own
// cleanup. Unmount between tests here, or a test finds the DOM of the
// previous test still on screen.
afterEach(() => {
  cleanup()
})
