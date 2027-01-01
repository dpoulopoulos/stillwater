import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'

import type { AccountPublic } from '@/api'
import { AddAccountDialog } from '@/components/add-account-dialog'
import { stubRoutes } from '@/test/backend'
import { renderWithQueryClient } from '@/test/render'

const rainyDay: AccountPublic = {
  id: '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e',
  name: 'Rainy day',
  type: 'savings',
  currency: 'EUR',
  created_at: '2026-12-31T10:00:00Z',
  role: 'owner',
  opening_balance: 0,
  balance: 0,
}

/** Put a backend that saves an account in the place of `fetch`. */
function stubSave() {
  return stubRoutes({
    'POST /api/v1/accounts': { body: rainyDay, status: 201 },
    'GET /api/v1/accounts': { body: [rainyDay] },
  })
}

/** Render the open dialog. Return the function that the dialog calls to open and to close. */
function renderDialog() {
  const onOpenChange = vi.fn<(open: boolean) => void>()
  renderWithQueryClient(<AddAccountDialog open onOpenChange={onOpenChange} />)
  return onOpenChange
}

/** Select a currency in the form, as a person does. */
async function selectCurrency(name: RegExp) {
  await userEvent.click(screen.getByRole('combobox', { name: 'Currency' }))
  await userEvent.click(screen.getByRole('option', { name }))
}

test('the dialog shows nothing when it is closed', () => {
  renderWithQueryClient(<AddAccountDialog open={false} onOpenChange={() => {}} />)

  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('the form has a field for the name, the type and the currency', () => {
  renderDialog()

  const dialog = screen.getByRole('dialog', { name: 'Add an account' })
  expect(within(dialog).getByRole('textbox', { name: 'Name' })).toHaveValue('')
  // The most usual type is selected at the start.
  expect(within(dialog).getByRole('combobox', { name: 'Type' })).toHaveValue('current')
  expect(within(dialog).getByRole('combobox', { name: 'Currency' })).toHaveTextContent(
    'Select a currency',
  )
})

test('the type field offers each type of account', () => {
  renderDialog()

  const options = within(screen.getByRole('combobox', { name: 'Type' })).getAllByRole('option')
  expect(options.map((option) => option.textContent)).toEqual([
    'Current',
    'Savings',
    'Cash',
    'Credit card',
  ])
})

test('the form sends the values of the account to the backend', async () => {
  const backend = stubSave()
  renderDialog()

  await userEvent.type(screen.getByRole('textbox', { name: 'Name' }), 'Rainy day')
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Type' }), 'Savings')
  await selectCurrency(/Euro/)
  await userEvent.click(screen.getByRole('button', { name: 'Add account' }))

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('POST')
  expect(new URL(request.url).pathname).toBe('/api/v1/accounts')
  expect(await request.json()).toEqual({ name: 'Rainy day', type: 'savings', currency: 'EUR' })
})

test('the dialog closes after the backend saves the account', async () => {
  stubSave()
  const onOpenChange = renderDialog()

  await userEvent.type(screen.getByRole('textbox', { name: 'Name' }), 'Rainy day')
  await selectCurrency(/Euro/)
  await userEvent.click(screen.getByRole('button', { name: 'Add account' }))

  await vi.waitFor(() => expect(onOpenChange).toHaveBeenCalledExactlyOnceWith(false))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('the form shows the message of the backend when it refuses the values', async () => {
  stubRoutes({
    'POST /api/v1/accounts': {
      body: {
        detail: [
          {
            type: 'string_too_short',
            loc: ['body', 'name'],
            msg: 'String should have at least 1 character',
          },
        ],
      },
      status: 422,
    },
  })
  const onOpenChange = renderDialog()

  // The browser accepts a name of spaces. The backend removes the spaces, and refuses the name.
  await userEvent.type(screen.getByRole('textbox', { name: 'Name' }), '   ')
  await selectCurrency(/Euro/)
  await userEvent.click(screen.getByRole('button', { name: 'Add account' }))

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'String should have at least 1 character.',
  )
  // The dialog stays open, with the values, so the person can correct them.
  expect(onOpenChange).not.toHaveBeenCalled()
  expect(screen.getByRole('textbox', { name: 'Name' })).toHaveValue('   ')
  expect(screen.getByRole('button', { name: 'Add account' })).toBeEnabled()
})

test('the form shows an error message when the backend fails', async () => {
  stubRoutes({
    'POST /api/v1/accounts': { body: { detail: 'Internal Server Error' }, status: 500 },
  })
  const onOpenChange = renderDialog()

  await userEvent.type(screen.getByRole('textbox', { name: 'Name' }), 'Rainy day')
  await selectCurrency(/Euro/)
  await userEvent.click(screen.getByRole('button', { name: 'Add account' }))

  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('The server does not answer. Try again in a moment.')
  // The message of such a failure is not for a person.
  expect(alert).not.toHaveTextContent('Internal Server Error')
  expect(onOpenChange).not.toHaveBeenCalled()
})

test('the form asks for a currency, and sends no request without one', async () => {
  const backend = stubSave()
  renderDialog()

  await userEvent.type(screen.getByRole('textbox', { name: 'Name' }), 'Rainy day')
  await userEvent.click(screen.getByRole('button', { name: 'Add account' }))

  expect(screen.getByRole('alert')).toHaveTextContent('Select a currency.')
  expect(backend).not.toHaveBeenCalled()
})

test('the form sends no request without a name', async () => {
  const backend = stubSave()
  renderDialog()

  await selectCurrency(/Euro/)
  await userEvent.click(screen.getByRole('button', { name: 'Add account' }))

  expect(screen.getByRole('textbox', { name: 'Name' })).toBeInvalid()
  expect(backend).not.toHaveBeenCalled()
})

test('the cancel button closes the dialog and sends no request', async () => {
  const backend = stubSave()
  const onOpenChange = renderDialog()

  await userEvent.type(screen.getByRole('textbox', { name: 'Name' }), 'Rainy day')
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))

  expect(onOpenChange).toHaveBeenCalledExactlyOnceWith(false)
  expect(backend).not.toHaveBeenCalled()
})
