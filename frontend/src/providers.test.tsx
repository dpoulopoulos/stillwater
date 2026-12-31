import { useQueryClient } from '@tanstack/react-query'
import { renderHook } from '@testing-library/react'
import { expect, test } from 'vitest'

import { queryClient } from '@/lib/query-client'
import { Providers } from '@/providers'

test('the providers give the query client of the app to a component', () => {
  const { result } = renderHook(() => useQueryClient(), { wrapper: Providers })

  expect(result.current).toBe(queryClient)
})
