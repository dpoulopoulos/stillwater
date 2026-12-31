import type { AccountRole, AccountType } from '@/api'

/** The name of each type of account, as a person reads it. */
export const ACCOUNT_TYPE_NAMES: Record<AccountType, string> = {
  cash: 'Cash',
  current: 'Current',
  savings: 'Savings',
  credit_card: 'Credit card',
}

/** The name of each role in an account, as a person reads it. */
export const ACCOUNT_ROLE_NAMES: Record<AccountRole, string> = {
  owner: 'Owner',
  writer: 'Writer',
  reader: 'Reader',
}

/** What a member with each role can do, as a short text. */
export const ACCOUNT_ROLE_TEXTS: Record<AccountRole, string> = {
  owner: 'Has every right.',
  writer: 'Can read and write.',
  reader: 'Can only read.',
}

/** The roles in the order of a form. The role with the most rights is first. */
export const ACCOUNT_ROLES: AccountRole[] = ['owner', 'writer', 'reader']

/** The types in the order of a form. The most usual one is first. */
export const ACCOUNT_TYPES: AccountType[] = ['current', 'savings', 'cash', 'credit_card']

/** The backend refuses a longer name. */
export const ACCOUNT_NAME_MAX_LENGTH = 100
