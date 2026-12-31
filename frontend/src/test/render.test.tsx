import { useQuery } from '@tanstack/react-query'
import { screen } from '@testing-library/react'
import { expect, test } from 'vitest'

import { usersMeOptions } from '@/api/@tanstack/react-query.gen'
import { stubBackend } from '@/test/backend'
import { renderWithQueryClient } from '@/test/render'

/** Show the name of the signed-in user. */
function UserName() {
  const { data, isPending, isError } = useQuery(usersMeOptions())

  if (isPending) return <p>Loading</p>
  if (isError) return <p>No user</p>
  return <p>{data.name}</p>
}

test('a component loads data with a query', async () => {
  stubBackend({ email: 'ada@example.com', name: 'Ada' })

  renderWithQueryClient(<UserName />)

  expect(screen.getByText('Loading')).toBeInTheDocument()
  expect(await screen.findByText('Ada')).toBeInTheDocument()
})

test('a query that fails is not tried again', async () => {
  const backend = stubBackend({ detail: 'Not authenticated' }, 401)

  renderWithQueryClient(<UserName />)

  expect(await screen.findByText('No user')).toBeInTheDocument()
  expect(backend).toHaveBeenCalledTimes(1)
})

test('each render starts with an empty cache', async () => {
  stubBackend({ email: 'ada@example.com', name: 'Ada' })
  const first = renderWithQueryClient(<UserName />)
  await screen.findByText('Ada')
  first.unmount()

  stubBackend({ email: 'grace@example.com', name: 'Grace' })
  renderWithQueryClient(<UserName />)

  // With the cache of the first render, the name is on the screen at once.
  expect(screen.getByText('Loading')).toBeInTheDocument()
  expect(await screen.findByText('Grace')).toBeInTheDocument()
})
