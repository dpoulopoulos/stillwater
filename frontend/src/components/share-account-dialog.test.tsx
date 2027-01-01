import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'

import type { AccountMemberPublic, AccountPublic, UserPublic } from '@/api'
import { ShareAccountDialog } from '@/components/share-account-dialog'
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

/** A second member. Google sent no name for this person. */
const grace: AccountMemberPublic = {
  user_id: '7a2d3b45-6c7e-4f8a-9b0c-1d2e3f4a5b6c',
  email: 'grace@example.com',
  name: null,
  role: 'reader',
}

/** A third member, who owns the account when the signed-in person does not. */
const hedy: AccountMemberPublic = {
  user_id: '8b3e4c56-7d8f-4a9b-8c1d-2e3f4a5b6c7d',
  email: 'hedy@example.com',
  name: 'Hedy Lamarr',
  role: 'owner',
}

const MEMBERS_PATH = `/api/v1/accounts/${everyday.id}/members`

/** Render the open dialog. Return the function that the dialog calls to open and to close. */
function renderDialog(account: AccountPublic = everyday) {
  const onOpenChange = vi.fn<(open: boolean) => void>()
  renderWithQueryClient(
    <ShareAccountDialog account={account} user={ada} open onOpenChange={onOpenChange} />,
  )
  return onOpenChange
}

/** Find the row of one member in the list, by the name or the email of the member. */
async function findMember(label: string) {
  const list = await screen.findByRole('list', { name: 'Members' })
  const row = within(list)
    .getAllByRole('listitem')
    .find((item) => within(item).queryByText(label) !== null)
  if (row === undefined) throw new Error(`The list has no member with the text ${label}.`)
  return row
}

test('the dialog shows nothing and sends no request when it is closed', () => {
  const backend = stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [adaMember] } })

  renderWithQueryClient(
    <ShareAccountDialog account={everyday} user={ada} open={false} onOpenChange={() => {}} />,
  )

  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(backend).not.toHaveBeenCalled()
})

test('the dialog names the account', () => {
  stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [adaMember] } })

  renderDialog()

  expect(screen.getByRole('dialog', { name: 'Share Everyday' })).toBeInTheDocument()
})

test('the dialog asks the backend for the members of the account', async () => {
  const backend = stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [adaMember] } })

  renderDialog()

  await screen.findByRole('list', { name: 'Members' })
  expect(backend).toHaveBeenCalledTimes(1)
  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('GET')
  expect(new URL(request.url).pathname).toBe(MEMBERS_PATH)
})

test('the dialog shows the name and the role of each member', async () => {
  stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [{ ...adaMember, role: 'reader' }, grace, hedy] } })

  renderDialog({ ...everyday, role: 'reader' })

  const row = await findMember('Hedy Lamarr')
  expect(within(row).getByText('Owner')).toBeInTheDocument()
  // The email tells two people with the same name apart.
  expect(within(row).getByText('hedy@example.com')).toBeInTheDocument()
})

test('the dialog shows the email of a member who has no name', async () => {
  stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [{ ...adaMember, role: 'reader' }, grace, hedy] } })

  renderDialog({ ...everyday, role: 'reader' })

  const row = await findMember('grace@example.com')
  expect(within(row).getByText('Reader')).toBeInTheDocument()
})

test('the dialog marks the row of the person who looks', async () => {
  stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [adaMember, grace] } })

  renderDialog()

  expect(within(await findMember('Ada Lovelace')).getByText('(you)')).toBeInTheDocument()
  expect(within(await findMember('grace@example.com')).queryByText('(you)')).toBeNull()
})

test('the dialog shows a loading state while the request runs', async () => {
  stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [adaMember] } })

  renderDialog()

  expect(screen.getByRole('status')).toHaveTextContent('Loading the members')
  // The loading state goes away when the answer comes.
  await screen.findByRole('list', { name: 'Members' })
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
})

test('the dialog shows an error message when the backend fails', async () => {
  stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: { detail: 'Internal Server Error' }, status: 500 },
  })

  renderDialog()

  expect(await screen.findByRole('alert')).toHaveTextContent('The server does not answer.')
  expect(screen.queryByRole('list')).not.toBeInTheDocument()
})

test('the dialog loads the members again when the person asks for it after a failure', async () => {
  let works = false
  stubRoutes({
    [`GET ${MEMBERS_PATH}`]: () =>
      works ? { body: [adaMember] } : { body: { detail: 'Internal Server Error' }, status: 500 },
  })
  renderDialog()
  await screen.findByRole('alert')

  works = true
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await findMember('Ada Lovelace')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test.each(['owner', 'writer', 'reader'] as const)('a %s sees the members', async (role) => {
  stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [{ ...adaMember, role }, grace] } })

  renderDialog({ ...everyday, role })

  const list = await screen.findByRole('list', { name: 'Members' })
  expect(within(list).getAllByRole('listitem')).toHaveLength(2)
})

/** Put an email in the form, select a role, and send the form. */
async function addMember(email: string, role?: string) {
  await userEvent.type(await screen.findByRole('textbox', { name: 'Email' }), email)
  if (role) await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Role' }), role)
  await userEvent.click(screen.getByRole('button', { name: 'Add' }))
}

test('an owner sees the form that adds a member', async () => {
  stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [adaMember] } })

  renderDialog()

  expect(await screen.findByRole('textbox', { name: 'Email' })).toHaveValue('')
  // The role with the fewest rights is the first selection.
  expect(screen.getByRole('combobox', { name: 'Role' })).toHaveValue('reader')
  expect(screen.getByRole('button', { name: 'Add' })).toBeInTheDocument()
})

test('the form tells what each role can do', async () => {
  stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [adaMember] } })

  renderDialog()

  expect(await screen.findByText('Has every right.')).toBeInTheDocument()
  expect(screen.getByText('Can read and write.')).toBeInTheDocument()
  expect(screen.getByText('Can only read.')).toBeInTheDocument()
})

test.each(['writer', 'reader'] as const)(
  'a %s does not see the form that adds a member',
  async (role) => {
    stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [{ ...adaMember, role }, hedy] } })

    renderDialog({ ...everyday, role })

    await screen.findByRole('list', { name: 'Members' })
    expect(screen.queryByRole('textbox', { name: 'Email' })).not.toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: 'Role' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Add' })).not.toBeInTheDocument()
  },
)

test('the form sends the email and the role to the backend', async () => {
  const backend = stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: [adaMember] },
    [`POST ${MEMBERS_PATH}`]: { body: { ...grace, role: 'writer' }, status: 201 },
  })
  renderDialog()

  await addMember('grace@example.com', 'Writer')

  const request = backend.mock.calls[1][0]
  expect(request.method).toBe('POST')
  expect(new URL(request.url).pathname).toBe(MEMBERS_PATH)
  expect(await request.json()).toEqual({ email: 'grace@example.com', role: 'writer' })
})

test('the dialog shows a new member with the selected role, with no reload of the page', async () => {
  // The backend keeps the members, as the real one does.
  const saved = [adaMember]
  const backend = stubRoutes({
    [`GET ${MEMBERS_PATH}`]: () => ({ body: [...saved] }),
    [`POST ${MEMBERS_PATH}`]: () => {
      saved.push({ ...grace, role: 'writer' })
      return { body: { ...grace, role: 'writer' }, status: 201 }
    },
  })
  const onOpenChange = renderDialog()

  await addMember('grace@example.com', 'Writer')

  const row = await findMember('grace@example.com')
  expect(within(row).getByRole('combobox')).toHaveValue('writer')
  // The dialog stays open, and the form is ready for the next person.
  expect(onOpenChange).not.toHaveBeenCalled()
  expect(screen.getByRole('textbox', { name: 'Email' })).toHaveValue('')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  // The dialog asked the backend again after the save.
  expect(backend.mock.calls.map(([request]) => request.method)).toEqual(['GET', 'POST', 'GET'])
})

test.each([
  ['nobody signed in with the email', 404, 'Nobody with this email has signed in to Stillwater.'],
  ['the person is already a member', 409, 'This person is already a member of the account.'],
])('the form shows the message of the backend when %s', async (_case, status, detail) => {
  stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: [adaMember] },
    [`POST ${MEMBERS_PATH}`]: { body: { detail }, status },
  })
  renderDialog()

  await addMember('grace@example.com')

  expect(await screen.findByRole('alert')).toHaveTextContent(detail)
  // The form keeps the email, so the person can correct it.
  expect(screen.getByRole('textbox', { name: 'Email' })).toHaveValue('grace@example.com')
  expect(screen.getByRole('button', { name: 'Add' })).toBeEnabled()
})

test('the form shows an error message when the backend fails', async () => {
  stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: [adaMember] },
    [`POST ${MEMBERS_PATH}`]: { body: { detail: 'Internal Server Error' }, status: 500 },
  })
  renderDialog()

  await addMember('grace@example.com')

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'The server does not answer. Try again in a moment.',
  )
})

test('the form sends no request without an email', async () => {
  const backend = stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [adaMember] } })
  renderDialog()

  await userEvent.click(await screen.findByRole('button', { name: 'Add' }))

  expect(screen.getByRole('textbox', { name: 'Email' })).toBeInvalid()
  expect(backend).toHaveBeenCalledTimes(1)
})

const GRACE_PATH = `${MEMBERS_PATH}/${grace.user_id}`
const ADA_PATH = `${MEMBERS_PATH}/${ada.id}`

test('an owner sees a control with the role of each member', async () => {
  stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [adaMember, grace] } })

  renderDialog()

  await screen.findByRole('list', { name: 'Members' })
  expect(screen.getByRole('combobox', { name: 'Role of grace@example.com' })).toHaveValue('reader')
  // An owner can also change their own role.
  expect(screen.getByRole('combobox', { name: 'Role of Ada Lovelace' })).toHaveValue('owner')
})

test('an owner sees a control that removes each other member', async () => {
  stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [adaMember, grace] } })

  renderDialog()

  await screen.findByRole('list', { name: 'Members' })
  expect(screen.getByRole('button', { name: 'Remove grace@example.com' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Remove Ada Lovelace' })).not.toBeInTheDocument()
})

test.each(['writer', 'reader'] as const)('a %s sees no controls for the members', async (role) => {
  stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [{ ...adaMember, role }, grace, hedy] } })

  renderDialog({ ...everyday, role })

  await screen.findByRole('list', { name: 'Members' })
  expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Remove/ })).not.toBeInTheDocument()
})

test('a change of a role goes to the backend', async () => {
  const backend = stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: [adaMember, grace] },
    [`PATCH ${GRACE_PATH}`]: { body: { ...grace, role: 'writer' } },
  })
  renderDialog()

  await userEvent.selectOptions(
    await screen.findByRole('combobox', { name: 'Role of grace@example.com' }),
    'Writer',
  )

  const request = backend.mock.calls[1][0]
  expect(request.method).toBe('PATCH')
  expect(new URL(request.url).pathname).toBe(GRACE_PATH)
  expect(await request.json()).toEqual({ role: 'writer' })
})

test('the dialog shows the new role after a change, with no reload of the page', async () => {
  // The backend keeps the members, as the real one does.
  let saved = [adaMember, grace]
  const backend = stubRoutes({
    [`GET ${MEMBERS_PATH}`]: () => ({ body: saved }),
    [`PATCH ${GRACE_PATH}`]: () => {
      saved = [adaMember, { ...grace, role: 'owner' }]
      return { body: saved[1] }
    },
  })
  renderDialog()

  const role = await screen.findByRole('combobox', { name: 'Role of grace@example.com' })
  await userEvent.selectOptions(role, 'Owner')

  await vi.waitFor(() =>
    expect(backend.mock.calls.map(([request]) => request.method)).toEqual(['GET', 'PATCH', 'GET']),
  )
  expect(screen.getByRole('combobox', { name: 'Role of grace@example.com' })).toHaveValue('owner')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('the dialog shows the message of the backend when a change takes the last owner', async () => {
  const detail = 'An account must have one owner or more. Make a different member an owner first.'
  stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: [adaMember, grace] },
    [`PATCH ${ADA_PATH}`]: { body: { detail }, status: 409 },
  })
  renderDialog()

  await userEvent.selectOptions(
    await screen.findByRole('combobox', { name: 'Role of Ada Lovelace' }),
    'Reader',
  )

  expect(await screen.findByRole('alert')).toHaveTextContent(detail)
  // The role did not change.
  expect(screen.getByRole('combobox', { name: 'Role of Ada Lovelace' })).toHaveValue('owner')
  expect(screen.getByRole('combobox', { name: 'Role of Ada Lovelace' })).toBeEnabled()
})

test('an owner who takes a lower role loses the form and the controls', async () => {
  let saved = [adaMember, hedy]
  stubRoutes({
    [`GET ${MEMBERS_PATH}`]: () => ({ body: saved }),
    [`PATCH ${ADA_PATH}`]: () => {
      saved = [{ ...adaMember, role: 'reader' }, hedy]
      return { body: saved[0] }
    },
  })
  renderDialog()

  await userEvent.selectOptions(
    await screen.findByRole('combobox', { name: 'Role of Ada Lovelace' }),
    'Reader',
  )

  await vi.waitFor(() => expect(screen.queryByRole('combobox')).not.toBeInTheDocument())
  expect(screen.queryByRole('textbox', { name: 'Email' })).not.toBeInTheDocument()
  expect(within(await findMember('Ada Lovelace')).getByText('Reader')).toBeInTheDocument()
})

test('a removal of a member goes to the backend', async () => {
  const backend = stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: [adaMember, grace] },
    // The real backend answers 204 with no body.
    [`DELETE ${GRACE_PATH}`]: { status: 204 },
  })
  renderDialog()

  await userEvent.click(await screen.findByRole('button', { name: 'Remove grace@example.com' }))

  const request = backend.mock.calls[1][0]
  expect(request.method).toBe('DELETE')
  expect(new URL(request.url).pathname).toBe(GRACE_PATH)
})

test('the dialog does not show a member after a removal, with no reload of the page', async () => {
  let saved = [adaMember, grace]
  const backend = stubRoutes({
    [`GET ${MEMBERS_PATH}`]: () => ({ body: saved }),
    [`DELETE ${GRACE_PATH}`]: () => {
      saved = [adaMember]
      return { status: 204 }
    },
  })
  const onOpenChange = renderDialog()

  await userEvent.click(await screen.findByRole('button', { name: 'Remove grace@example.com' }))

  const list = screen.getByRole('list', { name: 'Members' })
  await vi.waitFor(() =>
    expect(within(list).queryByText('grace@example.com')).not.toBeInTheDocument(),
  )
  expect(within(list).getByText('Ada Lovelace')).toBeInTheDocument()
  expect(onOpenChange).not.toHaveBeenCalled()
  expect(backend.mock.calls.map(([request]) => request.method)).toEqual(['GET', 'DELETE', 'GET'])
})

test('the dialog shows the message of the backend when it refuses a removal', async () => {
  stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: [adaMember, grace] },
    [`DELETE ${GRACE_PATH}`]: {
      body: { detail: 'The account has no member with this ID.' },
      status: 404,
    },
  })
  renderDialog()

  await userEvent.click(await screen.findByRole('button', { name: 'Remove grace@example.com' }))

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'The account has no member with this ID.',
  )
  expect(screen.getByRole('button', { name: 'Remove grace@example.com' })).toBeEnabled()
})

test('the dialog shows an error message when the backend fails for a member', async () => {
  stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: [adaMember, grace] },
    [`PATCH ${GRACE_PATH}`]: { body: { detail: 'Internal Server Error' }, status: 500 },
  })
  renderDialog()

  await userEvent.selectOptions(
    await screen.findByRole('combobox', { name: 'Role of grace@example.com' }),
    'Writer',
  )

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'The server does not answer. Try again in a moment.',
  )
})

test.each(['owner', 'writer', 'reader'] as const)(
  'a %s sees the action that leaves the account on their own row only',
  async (role) => {
    stubRoutes({ [`GET ${MEMBERS_PATH}`]: { body: [{ ...adaMember, role }, grace, hedy] } })

    renderDialog({ ...everyday, role })

    const row = await findMember('Ada Lovelace')
    expect(within(row).getByRole('button', { name: 'Leave' })).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Leave' })).toHaveLength(1)
  },
)

test('the dialog asks the person to confirm before the person leaves', async () => {
  const backend = stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: [{ ...adaMember, role: 'reader' }, hedy] },
  })
  const onOpenChange = renderDialog({ ...everyday, role: 'reader' })

  await userEvent.click(await screen.findByRole('button', { name: 'Leave' }))

  expect(screen.getByRole('alertdialog', { name: 'Leave Everyday?' })).toBeInTheDocument()
  // Nothing goes before the person confirms: the one request is the read of the members.
  expect(backend).toHaveBeenCalledTimes(1)
  expect(onOpenChange).not.toHaveBeenCalled()
})

test.each(['owner', 'writer', 'reader'] as const)(
  'the dialog closes after a %s leaves the account',
  async (role) => {
    const backend = stubRoutes({
      [`GET ${MEMBERS_PATH}`]: { body: [{ ...adaMember, role }, hedy] },
      // The real backend answers 204 with no body.
      [`DELETE ${ADA_PATH}`]: { status: 204 },
      'GET /api/v1/accounts': { body: [] },
    })
    const onOpenChange = renderDialog({ ...everyday, role })

    await userEvent.click(await screen.findByRole('button', { name: 'Leave' }))
    await userEvent.click(screen.getByRole('button', { name: 'Leave account' }))

    await vi.waitFor(() => expect(onOpenChange).toHaveBeenCalledExactlyOnceWith(false))
    const request = backend.mock.calls[1][0]
    expect(request.method).toBe('DELETE')
    expect(new URL(request.url).pathname).toBe(ADA_PATH)
    // The person cannot read the members now, so the dialog does not ask for them again.
    expect(backend).toHaveBeenCalledTimes(2)
  },
)

test('the dialog stays open when the person does not confirm', async () => {
  const backend = stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: [{ ...adaMember, role: 'reader' }, hedy] },
  })
  const onOpenChange = renderDialog({ ...everyday, role: 'reader' })

  await userEvent.click(await screen.findByRole('button', { name: 'Leave' }))
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))

  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  expect(screen.getByRole('dialog', { name: 'Share Everyday' })).toBeInTheDocument()
  expect(onOpenChange).not.toHaveBeenCalled()
  expect(backend).toHaveBeenCalledTimes(1)
})

test('the dialog stays open when the last owner cannot leave', async () => {
  const detail = 'An account must have one owner or more. Make a different member an owner first.'
  stubRoutes({
    [`GET ${MEMBERS_PATH}`]: { body: [adaMember, grace] },
    [`DELETE ${ADA_PATH}`]: { body: { detail }, status: 409 },
  })
  const onOpenChange = renderDialog()

  await userEvent.click(await screen.findByRole('button', { name: 'Leave' }))
  await userEvent.click(screen.getByRole('button', { name: 'Leave account' }))

  expect(await screen.findByRole('alert')).toHaveTextContent(detail)
  expect(onOpenChange).not.toHaveBeenCalled()
})
