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
