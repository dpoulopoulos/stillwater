import { useQuery } from '@tanstack/react-query'
import { Banknote, CreditCard, Landmark, type LucideIcon, PiggyBank } from 'lucide-react'

import type { AccountPublic, AccountRole, AccountType } from '@/api'
import { accountsListAllOptions } from '@/api/@tanstack/react-query.gen'
import { Button } from '@/components/ui/button'
import { failureText } from '@/lib/api-error'

/** The name and the icon of each type of account, as a person reads it. */
const TYPES: Record<AccountType, { name: string; icon: LucideIcon }> = {
  cash: { name: 'Cash', icon: Banknote },
  current: { name: 'Current', icon: Landmark },
  savings: { name: 'Savings', icon: PiggyBank },
  credit_card: { name: 'Credit card', icon: CreditCard },
}

/** The name of each role, as a person reads it. */
const ROLE_NAMES: Record<AccountRole, string> = {
  owner: 'Owner',
  writer: 'Writer',
  reader: 'Reader',
}

/** One account in the list. */
function AccountItem({ account }: { account: AccountPublic }) {
  const { name: typeName, icon: Icon } = TYPES[account.type]
  return (
    <li className="flex items-center gap-4 p-4">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-accent text-primary">
        <Icon aria-hidden="true" className="size-5" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="truncate font-medium">{account.name}</span>
        <span className="flex gap-1.5 text-sm text-muted-foreground">
          <span>{typeName}</span>
          <span aria-hidden="true">·</span>
          <span>{account.currency}</span>
        </span>
      </div>
      {/* The role of the person who looks. It is not always `owner`, because a different
          person can share an account. */}
      <span className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground">
        {ROLE_NAMES[account.role]}
      </span>
    </li>
  )
}

/** The accounts of the signed-in person. */
export function AccountList() {
  const {
    data: accounts,
    error,
    isPending,
    isFetching,
    refetch,
  } = useQuery(accountsListAllOptions())

  return (
    <section aria-labelledby="accounts-title" className="flex flex-col gap-4">
      <h2 id="accounts-title" className="font-heading text-xl font-semibold tracking-tight">
        Accounts
      </h2>
      {isPending ? (
        <p role="status" className="text-muted-foreground">
          Loading the accounts…
        </p>
      ) : error ? (
        <div className="flex flex-col items-start gap-3 rounded-xl border bg-card p-6">
          <p role="alert" className="text-destructive">
            {failureText(error)}
          </p>
          <Button variant="outline" disabled={isFetching} onClick={() => refetch()}>
            Try again
          </Button>
        </div>
      ) : accounts.length === 0 ? (
        <div className="rounded-xl border border-dashed bg-card p-8 text-center">
          <p className="font-medium">You have no accounts.</p>
        </div>
      ) : (
        <ul aria-labelledby="accounts-title" className="divide-y rounded-xl border bg-card">
          {accounts.map((account) => (
            <AccountItem key={account.id} account={account} />
          ))}
        </ul>
      )}
    </section>
  )
}
