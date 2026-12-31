import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

import { client } from '@/api/client.gen'
// The app puts each error of the API client in an `ApiError`. The tests must see the same errors.
import '@/lib/api-error'

// Vitest runs without globals, so Testing Library cannot register its own
// cleanup. Unmount between tests here, or a test finds the DOM of the
// previous test still on screen.
afterEach(() => {
  cleanup()
  // A test can put a stub in the place of `fetch`. Put the real one back.
  vi.unstubAllGlobals()
})

// A browser adds the address of the page to the path of a request. Node, which runs the
// tests, cannot do that. So the tests give the API client a full address.
client.setConfig({ baseUrl: 'http://localhost' })

// jsdom has no layout, so it does not have these two functions of a browser. The list of
// the currency picker calls them. Nothing has a size in a test, so they do nothing.
// A test file that runs in Node has no DOM, and needs neither.
if (typeof Element !== 'undefined') {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  Element.prototype.scrollIntoView ??= () => {}
}
