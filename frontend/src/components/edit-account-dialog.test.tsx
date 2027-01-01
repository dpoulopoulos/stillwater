import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'

import type { AccountPublic } from '@/api'
import { EditAccountDialog } from '@/components/edit-account-dialog'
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

const ROUTE = `PATCH /api/v1/accounts/${everyday.id}`

/** Put a backend that saves a change in the place of `fetch`. */
function stubSave() {
  return stubRoutes({
    [ROUTE]: { body: { ...everyday, name: 'Rainy day' } },
    'GET /api/v1/accounts': { body: [{ ...everyday, name: 'Rainy day' }] },
  })
}

/** Render the open dialog. Return the function that the dialog calls to open and to close. */
function renderDialog() {
  const onOpenChange = vi.fn<(open: boolean) => void>()
  renderWithQueryClient(<EditAccountDialog account={everyday} open onOpenChange={onOpenChange} />)
  return onOpenChange
}

/** Put a new name in the form, in the place of the old one. */
async function changeName(name: string) {
  const field = screen.getByRole('textbox', { name: 'Name' })
  await userEvent.clear(field)
  await userEvent.type(field, name)
}

test('the dialog shows nothing when it is closed', () => {
  renderWithQueryClient(
    <EditAccountDialog account={everyday} open={false} onOpenChange={() => {}} />,
  )

  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('the form starts with the name and the type of the account', () => {
  renderDialog()

  const dialog = screen.getByRole('dialog', { name: 'Edit the account' })
  expect(within(dialog).getByRole('textbox', { name: 'Name' })).toHaveValue('Everyday')
  expect(within(dialog).getByRole('combobox', { name: 'Type' })).toHaveValue('current')
})

test('the form shows the currency, but the person cannot change it', () => {
  renderDialog()

  const currency = screen.getByRole('textbox', { name: 'Currency' })
  expect(currency).toHaveValue('EUR · Euro')
  expect(currency).toBeDisabled()
  expect(screen.getByText('You cannot change the currency of an account.')).toBeInTheDocument()
})

test('the form sends only the changed values to the backend', async () => {
  const backend = stubSave()
  renderDialog()

  await changeName('Rainy day')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('PATCH')
  expect(new URL(request.url).pathname).toBe(`/api/v1/accounts/${everyday.id}`)
  // The type did not change, so the body does not have it. The backend refuses a currency.
  expect(await request.json()).toEqual({ name: 'Rainy day' })
})

test('the form sends a changed type to the backend', async () => {
  const backend = stubSave()
  renderDialog()

  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Type' }), 'Savings')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))

  expect(await backend.mock.calls[0][0].json()).toEqual({ type: 'savings' })
})

test('the dialog closes after the backend saves the change', async () => {
  stubSave()
  const onOpenChange = renderDialog()

  await changeName('Rainy day')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))

  await vi.waitFor(() => expect(onOpenChange).toHaveBeenCalledExactlyOnceWith(false))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('the dialog closes with no request when nothing changed', async () => {
  const backend = stubSave()
  const onOpenChange = renderDialog()

  await userEvent.click(screen.getByRole('button', { name: 'Save' }))

  expect(onOpenChange).toHaveBeenCalledExactlyOnceWith(false)
  expect(backend).not.toHaveBeenCalled()
})

test('the form shows the message of the backend when it refuses the change', async () => {
  stubRoutes({
    [ROUTE]: {
      body: { detail: 'Your role in this account does not permit this action.' },
      status: 403,
    },
  })
  const onOpenChange = renderDialog()

  await changeName('Rainy day')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Your role in this account does not permit this action.',
  )
  // The dialog stays open, with the values, so the person can correct them.
  expect(onOpenChange).not.toHaveBeenCalled()
  expect(screen.getByRole('textbox', { name: 'Name' })).toHaveValue('Rainy day')
  expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
})

test('the form shows an error message when the backend fails', async () => {
  stubRoutes({ [ROUTE]: { body: { detail: 'Internal Server Error' }, status: 500 } })
  const onOpenChange = renderDialog()

  await changeName('Rainy day')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'The server does not answer. Try again in a moment.',
  )
  expect(onOpenChange).not.toHaveBeenCalled()
})

test('the form sends no request without a name', async () => {
  const backend = stubSave()
  renderDialog()

  await userEvent.clear(screen.getByRole('textbox', { name: 'Name' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))

  expect(screen.getByRole('textbox', { name: 'Name' })).toBeInvalid()
  expect(backend).not.toHaveBeenCalled()
})

test('the cancel button closes the dialog and sends no request', async () => {
  const backend = stubSave()
  const onOpenChange = renderDialog()

  await changeName('Rainy day')
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))

  expect(onOpenChange).toHaveBeenCalledExactlyOnceWith(false)
  expect(backend).not.toHaveBeenCalled()
})
