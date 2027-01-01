import { type DefaultError, QueryClient } from '@tanstack/react-query'
import { expect, expectTypeOf, test, vi } from 'vitest'

import {
  type AccountMemberPublic,
  accountsAddMember,
  accountsCreate,
  accountsDelete,
  accountsGet,
  accountsListMembers,
  type AccountPublic,
  accountsRemoveMember,
  accountsUpdate,
  accountsUpdateMember,
  usersMe,
  type UserPublic,
} from '@/api'
import { usersMeOptions } from '@/api/@tanstack/react-query.gen'
import { ApiError } from '@/lib/api-error'
import { stubBackend } from '@/test/backend'

test('the client asks the backend for the signed-in user', async () => {
  const user: UserPublic = {
    id: '6f1c2a34-5b6d-4e7f-8a9b-0c1d2e3f4a5b',
    email: 'ada@example.com',
    name: 'Ada',
  }
  const backend = stubBackend(user)

  const { data } = await usersMe()

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('GET')
  expect(new URL(request.url).pathname).toBe('/api/v1/me')
  expect(data).toEqual(user)
  // The type of the answer comes from the schema.
  expectTypeOf(data).toEqualTypeOf<UserPublic | undefined>()
})

test('the client gives no user when nobody is signed in', async () => {
  const refusal = { detail: 'Not authenticated' }
  stubBackend(refusal, 401)

  const { data, error, response } = await usersMe()

  expect(data).toBeUndefined()
  expect(response?.status).toBe(401)
  // A call that does not throw gives the body of the answer, as its type tells.
  expect(error).toEqual(refusal)
})

test('the query options of a route load its data', async () => {
  const user: UserPublic = {
    id: '6f1c2a34-5b6d-4e7f-8a9b-0c1d2e3f4a5b',
    email: 'ada@example.com',
    name: 'Ada',
  }
  const backend = stubBackend(user)

  const data = await new QueryClient().fetchQuery(usersMeOptions())

  expect(new URL(backend.mock.calls[0][0].url).pathname).toBe('/api/v1/me')
  expect(data).toEqual(user)
  expectTypeOf(data).toEqualTypeOf<UserPublic>()
})

test('the query options of a route fail with an API error when the backend refuses', async () => {
  const refusal = { detail: 'Not authenticated' }
  stubBackend(refusal, 401)

  const query = new QueryClient().fetchQuery(usersMeOptions())

  await expect(query).rejects.toBeInstanceOf(ApiError)
  await expect(query).rejects.toMatchObject({
    message: 'Not authenticated',
    status: 401,
    body: refusal,
  })
  // A component reads the error of a query with this type.
  expectTypeOf<DefaultError>().toEqualTypeOf<ApiError>()
})

test('the API error keeps the text of an answer that is not JSON', async () => {
  const page = '<h1>Bad Gateway</h1>'
  vi.stubGlobal('fetch', async () => new Response(page, { status: 502 }))

  const query = new QueryClient().fetchQuery(usersMeOptions())

  await expect(query).rejects.toBeInstanceOf(ApiError)
  await expect(query).rejects.toMatchObject({
    message: 'The request failed with status 502.',
    status: 502,
    body: page,
  })
})

test('the API error has the messages of the values that the backend refuses', async () => {
  // FastAPI gives one entry for each value that breaks a rule.
  const refusal = {
    detail: [
      {
        type: 'string_too_short',
        loc: ['body', 'name'],
        msg: 'String should have at least 1 character',
      },
      {
        type: 'currency_unknown',
        loc: ['body', 'currency'],
        msg: 'The currency must be an ISO 4217 code in capital letters, for example EUR.',
      },
    ],
  }
  stubBackend(refusal, 422)

  const call = accountsCreate({
    body: { name: '', type: 'current', currency: 'eur' },
    throwOnError: true,
  })

  await expect(call).rejects.toBeInstanceOf(ApiError)
  await expect(call).rejects.toMatchObject({
    message:
      'String should have at least 1 character. The currency must be an ISO 4217 code in capital letters, for example EUR.',
    status: 422,
    body: refusal,
  })
})

test('the API error has no status when no answer comes', async () => {
  const failure = new TypeError('Failed to fetch')
  vi.stubGlobal('fetch', async () => {
    throw failure
  })

  const query = new QueryClient().fetchQuery(usersMeOptions())

  await expect(query).rejects.toBeInstanceOf(ApiError)
  await expect(query).rejects.toMatchObject({
    message: 'Failed to fetch',
    status: undefined,
    cause: failure,
  })
})

test('the client sends the values of a new account to the backend', async () => {
  const account: AccountPublic = {
    id: '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e',
    name: 'Everyday',
    type: 'current',
    currency: 'EUR',
    created_at: '2026-12-31T10:00:00Z',
    role: 'owner',
    opening_balance: 0,
    balance: 0,
  }
  const backend = stubBackend(account, 201)

  const { data } = await accountsCreate({
    body: { name: 'Everyday', type: 'current', currency: 'EUR' },
  })

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('POST')
  expect(new URL(request.url).pathname).toBe('/api/v1/accounts')
  expect(await request.json()).toEqual({
    name: 'Everyday',
    type: 'current',
    currency: 'EUR',
  })
  expect(data).toEqual(account)
  expectTypeOf(data).toEqualTypeOf<AccountPublic | undefined>()
})

test('the client puts the ID of an account in the path', async () => {
  const refusal = { detail: 'There is no account with this ID.' }
  const backend = stubBackend(refusal, 404)
  const id = '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e'

  const { data, error, response } = await accountsGet({
    path: { account_id: id },
  })

  expect(new URL(backend.mock.calls[0][0].url).pathname).toBe(`/api/v1/accounts/${id}`)
  expect(data).toBeUndefined()
  expect(response?.status).toBe(404)
  expect(error).toEqual(refusal)
})

test('the client sends only the changed values of an account to the backend', async () => {
  const account: AccountPublic = {
    id: '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e',
    name: 'Rainy day',
    type: 'current',
    currency: 'EUR',
    created_at: '2026-12-31T10:00:00Z',
    role: 'owner',
    opening_balance: 0,
    balance: 0,
  }
  const backend = stubBackend(account)

  const { data } = await accountsUpdate({
    path: { account_id: account.id },
    body: { name: 'Rainy day' },
  })

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('PATCH')
  expect(new URL(request.url).pathname).toBe(`/api/v1/accounts/${account.id}`)
  expect(await request.json()).toEqual({ name: 'Rainy day' })
  expect(data).toEqual(account)
  expectTypeOf(data).toEqualTypeOf<AccountPublic | undefined>()
})

test('the client gives the refusal when the role does not permit a delete', async () => {
  const refusal = { detail: 'Your role in this account does not permit this action.' }
  const backend = stubBackend(refusal, 403)
  const id = '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e'

  const { data, error, response } = await accountsDelete({ path: { account_id: id } })

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('DELETE')
  expect(new URL(request.url).pathname).toBe(`/api/v1/accounts/${id}`)
  expect(data).toBeUndefined()
  expect(response?.status).toBe(403)
  expect(error).toEqual(refusal)
})

test('the client asks the backend for the members of an account', async () => {
  const members: AccountMemberPublic[] = [
    {
      user_id: '6f1c2a34-5b6d-4e7f-8a9b-0c1d2e3f4a5b',
      email: 'ada@example.com',
      name: 'Ada',
      role: 'owner',
    },
    {
      user_id: '9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d',
      email: 'grace@example.com',
      name: null,
      role: 'reader',
    },
  ]
  const backend = stubBackend(members)
  const id = '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e'

  const { data } = await accountsListMembers({ path: { account_id: id } })

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('GET')
  expect(new URL(request.url).pathname).toBe(`/api/v1/accounts/${id}/members`)
  expect(data).toEqual(members)
  expectTypeOf(data).toEqualTypeOf<AccountMemberPublic[] | undefined>()
})

test('the client sends the email and the role of a new member to the backend', async () => {
  const member: AccountMemberPublic = {
    user_id: '9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d',
    email: 'grace@example.com',
    name: 'Grace',
    role: 'reader',
  }
  const backend = stubBackend(member, 201)
  const id = '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e'

  const { data } = await accountsAddMember({
    path: { account_id: id },
    body: { email: 'grace@example.com', role: 'reader' },
  })

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('POST')
  expect(new URL(request.url).pathname).toBe(`/api/v1/accounts/${id}/members`)
  expect(await request.json()).toEqual({ email: 'grace@example.com', role: 'reader' })
  expect(data).toEqual(member)
  expectTypeOf(data).toEqualTypeOf<AccountMemberPublic | undefined>()
})

test('the client gives the refusal when nobody signed in with the email of a new member', async () => {
  const refusal = { detail: 'Nobody with this email has signed in to Stillwater.' }
  stubBackend(refusal, 404)

  const { data, error, response } = await accountsAddMember({
    path: { account_id: '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e' },
    body: { email: 'nobody@example.com', role: 'reader' },
  })

  expect(data).toBeUndefined()
  expect(response?.status).toBe(404)
  expect(error).toEqual(refusal)
})

test('the client sends the new role of a member to the backend', async () => {
  const member: AccountMemberPublic = {
    user_id: '9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d',
    email: 'grace@example.com',
    name: 'Grace',
    role: 'writer',
  }
  const backend = stubBackend(member)
  const id = '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e'

  const { data } = await accountsUpdateMember({
    path: { account_id: id, user_id: member.user_id },
    body: { role: 'writer' },
  })

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('PATCH')
  expect(new URL(request.url).pathname).toBe(`/api/v1/accounts/${id}/members/${member.user_id}`)
  expect(await request.json()).toEqual({ role: 'writer' })
  expect(data).toEqual(member)
  expectTypeOf(data).toEqualTypeOf<AccountMemberPublic | undefined>()
})

test('the client gives the refusal when a removal takes the last owner from an account', async () => {
  const refusal = {
    detail: 'An account must have one owner or more. Make a different member an owner first.',
  }
  const backend = stubBackend(refusal, 409)
  const id = '0b9d4c1e-2f3a-4b5c-8d6e-7f8a9b0c1d2e'
  const userId = '6f1c2a34-5b6d-4e7f-8a9b-0c1d2e3f4a5b'

  const { data, error, response } = await accountsRemoveMember({
    path: { account_id: id, user_id: userId },
  })

  const request = backend.mock.calls[0][0]
  expect(request.method).toBe('DELETE')
  expect(new URL(request.url).pathname).toBe(`/api/v1/accounts/${id}/members/${userId}`)
  expect(data).toBeUndefined()
  expect(response?.status).toBe(409)
  expect(error).toEqual(refusal)
})
