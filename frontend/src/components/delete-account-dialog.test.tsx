import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'

import type { AccountPublic } from '@/api'
import { DeleteAccountDialog } from '@/components/delete-account-dialog'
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

const ROUTE = `DELETE /api/v1/accounts/${everyday.id}`

/** Put a backend that deletes the account in the place of `fetch`. */
function stubDelete() {
  return stubRoutes({
    // The real backend answers 204 with no body.
    [ROUTE]: { status: 204 },
    'GET /api/v1/accounts': { body: [] },
  })
}

/** Render the open dialog. Return the function that the dialog calls to open and to close. */
function renderDialog() {
  const onOpenChange = vi.fn<(open: boolean) => void>()
  renderWithQueryClient(<DeleteAccountDialog account={everyday} open onOpenChange={onOpenChange} />)
  return onOpenChange
}

test('the dialog shows nothing when it is closed', () => {
  renderWithQueryClient(
    <DeleteAccountDialog account={everyday} open={false} onOpenChange={() => {}} />,
  )

  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
})

test('the dialog asks the person to confirm, and names the account', () => {
  renderDialog()

  expect(screen.getByRole('alertdialog', { name: 'Delete Everyday?' })).toBeInTheDocument()
})

test('the dialog tells that the account goes for each member', () => {
  renderDialog()

  const dialog = screen.getByRole('alertdialog')
  expect(within(dialog).getByText(/The account goes for each member/)).toBeInTheDocument()
  expect(within(dialog).getByText(/You cannot undo this/)).toBeInTheDocument()
})

test('the dialog sends no request before the person confirms', () => {
  const backend = stubDelete()

  renderDialog()

  expect(backend).not.toHaveBeenCalled()
})

test('the dialog asks the backend to delete the account after the person confirms', async () => {
  const backend = stubDelete()
  renderDialog()

  await userEvent.click(screen.getByRole('button', { name: 'Delete account' }))

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('DELETE')
  expect(new URL(request.url).pathname).toBe(`/api/v1/accounts/${everyday.id}`)
})

test('the dialog closes after the backend deletes the account', async () => {
  stubDelete()
  const onOpenChange = renderDialog()

  await userEvent.click(screen.getByRole('button', { name: 'Delete account' }))

  await vi.waitFor(() => expect(onOpenChange).toHaveBeenCalledExactlyOnceWith(false))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('the dialog shows the message of the backend when it refuses the delete', async () => {
  stubRoutes({
    [ROUTE]: {
      body: { detail: 'Your role in this account does not permit this action.' },
      status: 403,
    },
  })
  const onOpenChange = renderDialog()

  await userEvent.click(screen.getByRole('button', { name: 'Delete account' }))

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Your role in this account does not permit this action.',
  )
  // The dialog stays open, so the person sees the reason.
  expect(onOpenChange).not.toHaveBeenCalled()
  expect(screen.getByRole('button', { name: 'Delete account' })).toBeEnabled()
})

test('the dialog shows an error message when the backend fails', async () => {
  stubRoutes({ [ROUTE]: { body: { detail: 'Internal Server Error' }, status: 500 } })
  const onOpenChange = renderDialog()

  await userEvent.click(screen.getByRole('button', { name: 'Delete account' }))

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'The server does not answer. Try again in a moment.',
  )
  expect(onOpenChange).not.toHaveBeenCalled()
})

test('the cancel button closes the dialog and sends no request', async () => {
  const backend = stubDelete()
  const onOpenChange = renderDialog()

  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))

  expect(onOpenChange).toHaveBeenCalledExactlyOnceWith(false)
  expect(backend).not.toHaveBeenCalled()
})
