import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'

import type { AccountMemberPublic, AccountPublic, UserPublic } from '@/api'
import { AccountList } from '@/components/account-list'
import { stubRoutes } from '@/test/backend'
import { renderWithQueryClient } from '@/test/render'

const everyday: AccountPublic = {
  id: '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e',
  name: 'Everyday',
  type: 'current',
  currency: 'EUR',
  created_at: '2026-12-31T10:00:00Z',
  role: 'owner',
  opening_balance: 0,
  balance: 0,
}

const card: AccountPublic = {
  id: '1c0e5d2f-3a4b-4c6d-9e7f-8a9b0c1d2e3f',
  name: 'Travel card',
  type: 'credit_card',
  currency: 'USD',
  created_at: '2026-12-31T11:00:00Z',
  // A second person shared this account.
  role: 'reader',
  opening_balance: 0,
  balance: 0,
}

/** The person who is signed in. */
const ada: UserPublic = {
  id: '6f1c2a34-5b6d-4e7f-8a9b-0c1d2e3f4a5b',
  email: 'ada@example.com',
  name: 'Ada Lovelace',
}

const adaMember: AccountMemberPublic = {
  user_id: ada.id,
  email: ada.email,
  name: ada.name,
  role: 'owner',
}

/** A second owner, so the signed-in person can take a lower role or leave. */
const hedy: AccountMemberPublic = {
  user_id: '8b3e4c56-7d8f-4a9b-8c1d-2e3f4a5b6c7d',
  email: 'hedy@example.com',
  name: 'Hedy Lamarr',
  role: 'owner',
}

test('the list asks the backend for the accounts', async () => {
  const backend = stubRoutes({ 'GET /api/v1/accounts': { body: [everyday] } })

  renderWithQueryClient(<AccountList user={ada} />)

  await screen.findByRole('list', { name: 'Accounts' })
  expect(backend).toHaveBeenCalledTimes(1)
  expect(backend.mock.calls[0][0].method).toBe('GET')
})

test('the list shows the name, the type, the currency and the role of each account', async () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: [everyday, card] } })

  renderWithQueryClient(<AccountList user={ada} />)

  const list = await screen.findByRole('list', { name: 'Accounts' })
  const [first, second] = within(list).getAllByRole('listitem')
  expect(within(first).getByText('Everyday')).toBeInTheDocument()
  expect(within(first).getByText('Current')).toBeInTheDocument()
  expect(within(first).getByText('EUR')).toBeInTheDocument()
  expect(within(first).getByText('Owner')).toBeInTheDocument()
  expect(within(second).getByText('Travel card')).toBeInTheDocument()
  // The backend writes this type as `credit_card`.
  expect(within(second).getByText('Credit card')).toBeInTheDocument()
  expect(within(second).getByText('USD')).toBeInTheDocument()
  expect(within(second).getByText('Reader')).toBeInTheDocument()
})

test('the list shows a loading state while the request runs', async () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: [everyday] } })

  renderWithQueryClient(<AccountList user={ada} />)

  expect(screen.getByRole('status')).toHaveTextContent('Loading the accounts')
  // The loading state goes away when the answer comes.
  await screen.findByRole('list', { name: 'Accounts' })
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
})

test('the list shows a text when the person has no accounts', async () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: [] } })

  renderWithQueryClient(<AccountList user={ada} />)

  expect(await screen.findByText('You have no accounts.')).toBeInTheDocument()
  expect(screen.queryByRole('list')).not.toBeInTheDocument()
  // An empty list is not a failure.
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('the list shows an error message when the backend fails', async () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: { detail: 'Internal Server Error' }, status: 500 } })

  renderWithQueryClient(<AccountList user={ada} />)

  expect(await screen.findByRole('alert')).toHaveTextContent('The server does not answer.')
  expect(screen.queryByRole('list')).not.toBeInTheDocument()
})

test('the list loads again when the person asks for it after a failure', async () => {
  let works = false
  stubRoutes({
    'GET /api/v1/accounts': () =>
      works ? { body: [everyday] } : { body: { detail: 'Internal Server Error' }, status: 500 },
  })
  renderWithQueryClient(<AccountList user={ada} />)
  await screen.findByRole('alert')

  works = true
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))

  const list = await screen.findByRole('list', { name: 'Accounts' })
  expect(within(list).getByText('Everyday')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('the text for a person with no accounts has the one button that opens the form', async () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: [] } })
  renderWithQueryClient(<AccountList user={ada} />)
  await screen.findByText('You have no accounts.')

  // One clear action: the page has no second button for the same thing.
  await userEvent.click(screen.getByRole('button', { name: 'Add account' }))

  expect(screen.getByRole('dialog', { name: 'Add an account' })).toBeInTheDocument()
})

test('the list has a button that opens the form', async () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: [everyday] } })
  renderWithQueryClient(<AccountList user={ada} />)
  await screen.findByRole('list', { name: 'Accounts' })
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Add account' }))

  expect(screen.getByRole('dialog', { name: 'Add an account' })).toBeInTheDocument()
})

test('the list has no button for the form while it loads or after a failure', async () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: { detail: 'Internal Server Error' }, status: 500 } })

  renderWithQueryClient(<AccountList user={ada} />)

  expect(screen.queryByRole('button', { name: 'Add account' })).not.toBeInTheDocument()
  await screen.findByRole('alert')
  expect(screen.queryByRole('button', { name: 'Add account' })).not.toBeInTheDocument()
})

test('the list shows a new account after a save, with no reload of the page', async () => {
  // The backend keeps the accounts, as the real one does.
  const saved: AccountPublic[] = []
  const backend = stubRoutes({
    'GET /api/v1/accounts': () => ({ body: [...saved] }),
    'POST /api/v1/accounts': () => {
      saved.push(everyday)
      return { body: everyday, status: 201 }
    },
  })
  renderWithQueryClient(<AccountList user={ada} />)
  await screen.findByText('You have no accounts.')

  await userEvent.click(screen.getByRole('button', { name: 'Add account' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Name' }), 'Everyday')
  await userEvent.click(screen.getByRole('combobox', { name: 'Currency' }))
  await userEvent.click(screen.getByRole('option', { name: /Euro/ }))
  await userEvent.click(
    within(screen.getByRole('dialog')).getByRole('button', { name: 'Add account' }),
  )

  const list = await screen.findByRole('list', { name: 'Accounts' })
  expect(within(list).getByText('Everyday')).toBeInTheDocument()
  expect(screen.queryByText('You have no accounts.')).not.toBeInTheDocument()
  // The dialog closes, and the form is empty when it opens again.
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Add account' }))
  expect(screen.getByRole('textbox', { name: 'Name' })).toHaveValue('')
  // The list asked the backend again after the save: two reads, and one save between them.
  expect(backend.mock.calls.map(([request]) => request.method)).toEqual(['GET', 'POST', 'GET'])
})

test('an owner sees the action that deletes an account', async () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: [everyday] } })
  renderWithQueryClient(<AccountList user={ada} />)
  await screen.findByRole('list', { name: 'Accounts' })

  await userEvent.click(screen.getByRole('button', { name: 'Delete Everyday' }))

  expect(screen.getByRole('alertdialog', { name: 'Delete Everyday?' })).toBeInTheDocument()
})

test('an owner sees the action that changes an account', async () => {
  stubRoutes({ 'GET /api/v1/accounts': { body: [everyday] } })
  renderWithQueryClient(<AccountList user={ada} />)
  await screen.findByRole('list', { name: 'Accounts' })

  await userEvent.click(screen.getByRole('button', { name: 'Edit Everyday' }))

  const dialog = screen.getByRole('dialog', { name: 'Edit the account' })
  expect(within(dialog).getByRole('textbox', { name: 'Name' })).toHaveValue('Everyday')
})

test.each(['writer', 'reader'] as const)(
  'a %s does not see the actions that change and delete an account',
  async (role) => {
    stubRoutes({ 'GET /api/v1/accounts': { body: [everyday, { ...card, role }] } })

    renderWithQueryClient(<AccountList user={ada} />)

    await screen.findByRole('list', { name: 'Accounts' })
    // The person owns the first account, and not the second.
    expect(screen.getByRole('button', { name: 'Edit Everyday' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Delete Everyday' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Edit Travel card' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Delete Travel card' })).not.toBeInTheDocument()
  },
)

test('the list shows the new name after a change, with no reload of the page', async () => {
  // The backend keeps the account, as the real one does.
  let saved = everyday
  const backend = stubRoutes({
    'GET /api/v1/accounts': () => ({ body: [saved] }),
    [`PATCH /api/v1/accounts/${everyday.id}`]: () => {
      saved = { ...everyday, name: 'Rainy day' }
      return { body: saved }
    },
  })
  renderWithQueryClient(<AccountList user={ada} />)
  await screen.findByRole('list', { name: 'Accounts' })

  await userEvent.click(screen.getByRole('button', { name: 'Edit Everyday' }))
  const name = screen.getByRole('textbox', { name: 'Name' })
  await userEvent.clear(name)
  await userEvent.type(name, 'Rainy day')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))

  const list = screen.getByRole('list', { name: 'Accounts' })
  expect(await within(list).findByText('Rainy day')).toBeInTheDocument()
  expect(within(list).queryByText('Everyday')).not.toBeInTheDocument()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  // The list asked the backend again after the change.
  expect(backend.mock.calls.map(([request]) => request.method)).toEqual(['GET', 'PATCH', 'GET'])
})

test('the list does not show an account after a delete, with no reload of the page', async () => {
  // The backend keeps the accounts, as the real one does.
  let saved = [everyday, { ...card, role: 'owner' as const }]
  const backend = stubRoutes({
    'GET /api/v1/accounts': () => ({ body: saved }),
    [`DELETE /api/v1/accounts/${everyday.id}`]: () => {
      saved = saved.filter((account) => account.id !== everyday.id)
      return { status: 204 }
    },
  })
  renderWithQueryClient(<AccountList user={ada} />)
  await screen.findByRole('list', { name: 'Accounts' })

  await userEvent.click(screen.getByRole('button', { name: 'Delete Everyday' }))
  // Nothing goes before the person confirms.
  expect(backend).toHaveBeenCalledTimes(1)
  await userEvent.click(screen.getByRole('button', { name: 'Delete account' }))

  const list = screen.getByRole('list', { name: 'Accounts' })
  await vi.waitFor(() => expect(within(list).queryByText('Everyday')).not.toBeInTheDocument())
  expect(within(list).getByText('Travel card')).toBeInTheDocument()
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  // The list asked the backend again after the delete.
  expect(backend.mock.calls.map(([request]) => request.method)).toEqual(['GET', 'DELETE', 'GET'])
})

test('the list shows the text for no accounts after a delete of the last one', async () => {
  let saved = [everyday]
  stubRoutes({
    'GET /api/v1/accounts': () => ({ body: saved }),
    [`DELETE /api/v1/accounts/${everyday.id}`]: () => {
      saved = []
      return { status: 204 }
    },
  })
  renderWithQueryClient(<AccountList user={ada} />)
  await screen.findByRole('list', { name: 'Accounts' })

  await userEvent.click(screen.getByRole('button', { name: 'Delete Everyday' }))
  await userEvent.click(screen.getByRole('button', { name: 'Delete account' }))

  expect(await screen.findByText('You have no accounts.')).toBeInTheDocument()
  expect(screen.queryByRole('list')).not.toBeInTheDocument()
})

test('the list keeps an account when the person does not confirm the delete', async () => {
  const backend = stubRoutes({ 'GET /api/v1/accounts': { body: [everyday] } })
  renderWithQueryClient(<AccountList user={ada} />)
  await screen.findByRole('list', { name: 'Accounts' })

  await userEvent.click(screen.getByRole('button', { name: 'Delete Everyday' }))
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))

  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  expect(within(screen.getByRole('list', { name: 'Accounts' })).getByText('Everyday')).toBeVisible()
  expect(backend).toHaveBeenCalledTimes(1)
})

test.each(['owner', 'writer', 'reader'] as const)(
  'a %s sees the action that shares an account',
  async (role) => {
    stubRoutes({
      'GET /api/v1/accounts': { body: [{ ...card, role }] },
      [`GET /api/v1/accounts/${card.id}/members`]: { body: [{ ...adaMember, role }, hedy] },
    })
    renderWithQueryClient(<AccountList user={ada} />)
    await screen.findByRole('list', { name: 'Accounts' })

    await userEvent.click(screen.getByRole('button', { name: 'Share Travel card' }))

    const dialog = screen.getByRole('dialog', { name: 'Share Travel card' })
    // The dialog knows who looks, so it marks the row of the person.
    expect(await within(dialog).findByText('(you)')).toBeInTheDocument()
  },
)

test('the list does not show an account after the person leaves it, with no reload of the page', async () => {
  // The backend keeps the accounts, as the real one does.
  let saved = [everyday, card]
  const backend = stubRoutes({
    'GET /api/v1/accounts': () => ({ body: saved }),
    [`GET /api/v1/accounts/${card.id}/members`]: {
      body: [{ ...adaMember, role: 'reader' }, hedy],
    },
    [`DELETE /api/v1/accounts/${card.id}/members/${ada.id}`]: () => {
      saved = [everyday]
      return { status: 204 }
    },
  })
  renderWithQueryClient(<AccountList user={ada} />)
  const list = await screen.findByRole('list', { name: 'Accounts' })

  await userEvent.click(screen.getByRole('button', { name: 'Share Travel card' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Leave' }))
  await userEvent.click(screen.getByRole('button', { name: 'Leave account' }))

  await vi.waitFor(() => expect(within(list).queryByText('Travel card')).not.toBeInTheDocument())
  expect(within(list).getByText('Everyday')).toBeInTheDocument()
  // The two dialogs close.
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  // The list asked the backend again after the person left.
  expect(backend.mock.calls.map(([request]) => request.method)).toEqual([
    'GET',
    'GET',
    'DELETE',
    'GET',
  ])
})

test('the list shows the new role of the person after the person takes a lower role', async () => {
  let role: AccountPublic['role'] = 'owner'
  stubRoutes({
    'GET /api/v1/accounts': () => ({ body: [{ ...everyday, role }] }),
    [`GET /api/v1/accounts/${everyday.id}/members`]: () => ({
      body: [{ ...adaMember, role }, hedy],
    }),
    [`PATCH /api/v1/accounts/${everyday.id}/members/${ada.id}`]: () => {
      role = 'reader'
      return { body: { ...adaMember, role } }
    },
  })
  renderWithQueryClient(<AccountList user={ada} />)
  const list = await screen.findByRole('list', { name: 'Accounts' })
  expect(within(list).getByText('Owner')).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Share Everyday' }))
  await userEvent.selectOptions(
    await screen.findByRole('combobox', { name: 'Role of Ada Lovelace' }),
    'Reader',
  )

  expect(await within(list).findByText('Reader')).toBeInTheDocument()
  expect(within(list).queryByText('Owner')).not.toBeInTheDocument()
})
