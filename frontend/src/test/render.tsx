import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactElement, ReactNode } from 'react'

/**
 * Render a component that loads data with a query. Each call makes a new query client,
 * so a test does not see the data of a different test.
 */
export function renderWithQueryClient(ui: ReactElement) {
  const queryClient = new QueryClient({
    // The app tries a failed query again, with a wait before each try. A test must see
    // the failure at once.
    defaultOptions: { queries: { retry: false } },
  })

  function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  }

  return render(ui, { wrapper: Wrapper })
}
