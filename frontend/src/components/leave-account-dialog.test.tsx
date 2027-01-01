import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'

import type { AccountPublic, UserPublic } from '@/api'
import { LeaveAccountDialog } from '@/components/leave-account-dialog'
import { stubRoutes } from '@/test/backend'
import { renderWithQueryClient } from '@/test/render'

const card: AccountPublic = {
  id: '1c0e5d2f-3a4b-4c6d-9e7f-8a9b0c1d2e3f',
  name: 'Travel card',
  type: 'credit_card',
  currency: 'USD',
  created_at: '2026-12-31T11:00:00Z',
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

const PATH = `/api/v1/accounts/${card.id}/members/${ada.id}`

/** Put a backend that takes the person from the account in the place of `fetch`. */
function stubLeave() {
  return stubRoutes({
    // The real backend answers 204 with no body.
    [`DELETE ${PATH}`]: { status: 204 },
    'GET /api/v1/accounts': { body: [] },
  })
}

/** Render the open dialog. Return the two functions that the dialog calls. */
function renderDialog() {
  const onOpenChange = vi.fn<(open: boolean) => void>()
  const onLeft = vi.fn<() => void>()
  renderWithQueryClient(
    <LeaveAccountDialog
      account={card}
      user={ada}
      open
      onOpenChange={onOpenChange}
      onLeft={onLeft}
    />,
  )
  return { onOpenChange, onLeft }
}

test('the dialog shows nothing when it is closed', () => {
  renderWithQueryClient(
    <LeaveAccountDialog
      account={card}
      user={ada}
      open={false}
      onOpenChange={() => {}}
      onLeft={() => {}}
    />,
  )

  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
})

test('the dialog asks the person to confirm, and names the account', () => {
  renderDialog()

  const dialog = screen.getByRole('alertdialog', { name: 'Leave Travel card?' })
  expect(within(dialog).getByText(/You lose your access to the account/)).toBeInTheDocument()
})

test('the dialog sends no request before the person confirms', () => {
  const backend = stubLeave()

  renderDialog()

  expect(backend).not.toHaveBeenCalled()
})

test('the dialog asks the backend to remove the person after the person confirms', async () => {
  const backend = stubLeave()
  renderDialog()

  await userEvent.click(screen.getByRole('button', { name: 'Leave account' }))

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('DELETE')
  // The person removes themselves, with their own user ID.
  expect(new URL(request.url).pathname).toBe(PATH)
})

test('the dialog closes and tells the parent after the person left', async () => {
  stubLeave()
  const { onOpenChange, onLeft } = renderDialog()

  await userEvent.click(screen.getByRole('button', { name: 'Leave account' }))

  await vi.waitFor(() => expect(onLeft).toHaveBeenCalledOnce())
  expect(onOpenChange).toHaveBeenCalledExactlyOnceWith(false)
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('the dialog shows the message of the backend when the account must keep one owner', async () => {
  const detail = 'An account must have one owner or more. Make a different member an owner first.'
  stubRoutes({ [`DELETE ${PATH}`]: { body: { detail }, status: 409 } })
  const { onOpenChange, onLeft } = renderDialog()

  await userEvent.click(screen.getByRole('button', { name: 'Leave account' }))

  expect(await screen.findByRole('alert')).toHaveTextContent(detail)
  // The dialog stays open, so the person sees the reason.
  expect(onOpenChange).not.toHaveBeenCalled()
  expect(onLeft).not.toHaveBeenCalled()
  expect(screen.getByRole('button', { name: 'Leave account' })).toBeEnabled()
})

test('the dialog shows an error message when the backend fails', async () => {
  stubRoutes({ [`DELETE ${PATH}`]: { body: { detail: 'Internal Server Error' }, status: 500 } })
  const { onLeft } = renderDialog()

  await userEvent.click(screen.getByRole('button', { name: 'Leave account' }))

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'The server does not answer. Try again in a moment.',
  )
  expect(onLeft).not.toHaveBeenCalled()
})

test('the cancel button closes the dialog and sends no request', async () => {
  const backend = stubLeave()
  const { onOpenChange, onLeft } = renderDialog()

  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))

  expect(onOpenChange).toHaveBeenCalledExactlyOnceWith(false)
  expect(onLeft).not.toHaveBeenCalled()
  expect(backend).not.toHaveBeenCalled()
})
