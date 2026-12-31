import { useQuery } from '@tanstack/react-query'
import {
  Banknote,
  CreditCard,
  Landmark,
  type LucideIcon,
  Pencil,
  PiggyBank,
  Plus,
  Trash2,
  Users,
} from 'lucide-react'
import { useState } from 'react'

import type { AccountPublic, AccountType, UserPublic } from '@/api'
import { accountsListAllOptions } from '@/api/@tanstack/react-query.gen'
import { AddAccountDialog } from '@/components/add-account-dialog'
import { DeleteAccountDialog } from '@/components/delete-account-dialog'
import { EditAccountDialog } from '@/components/edit-account-dialog'
import { ShareAccountDialog } from '@/components/share-account-dialog'
import { Button } from '@/components/ui/button'
import { ACCOUNT_ROLE_NAMES, ACCOUNT_TYPE_NAMES } from '@/lib/account-names'
import { failureText } from '@/lib/api-error'

/** The icon of each type of account. */
const TYPE_ICONS: Record<AccountType, LucideIcon> = {
  cash: Banknote,
  current: Landmark,
  savings: PiggyBank,
  credit_card: CreditCard,
}

/**
 * One account in the list. `onShare` opens the dialog with its members, `onEdit` opens the
 * form that changes it, and `onDelete` opens the question that deletes it.
 */
function AccountItem({
  account,
  onShare,
  onEdit,
  onDelete,
}: {
  account: AccountPublic
  onShare: () => void
  onEdit: () => void
  onDelete: () => void
}) {
  const Icon = TYPE_ICONS[account.type]
  // The backend lets only an owner change or delete an account. So the other roles see
  // only the action that shows the members.
  const isOwner = account.role === 'owner'
  return (
    <li className="flex items-center gap-4 p-4">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-accent text-primary">
        <Icon aria-hidden="true" className="size-5" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="truncate font-medium">{account.name}</span>
        <span className="flex gap-1.5 text-sm text-muted-foreground">
          <span>{ACCOUNT_TYPE_NAMES[account.type]}</span>
          <span aria-hidden="true">·</span>
          <span>{account.currency}</span>
        </span>
      </div>
      {/* The role of the person who looks. It is not always `owner`, because a different
          person can share an account. */}
      <span className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground">
        {ACCOUNT_ROLE_NAMES[account.role]}
      </span>
      <div className="flex gap-1">
        {/* The name of the account is in the label, so a screen reader tells the buttons
            of two accounts apart. Each member can read the members, and can leave the
            account there. So each role sees the first button. */}
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={`Share ${account.name}`}
          title="Share"
          onClick={onShare}
        >
          <Users aria-hidden="true" />
        </Button>
        {isOwner && (
          <>
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={`Edit ${account.name}`}
              title="Edit"
              onClick={onEdit}
            >
              <Pencil aria-hidden="true" />
            </Button>
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={`Delete ${account.name}`}
              title="Delete"
              onClick={onDelete}
            >
              <Trash2 aria-hidden="true" />
            </Button>
          </>
        )}
      </div>
    </li>
  )
}

/**
 * The accounts of the signed-in person, with a button that opens the form for a new account.
 * `user` is that person: the dialog with the members must know which member looks.
 */
export function AccountList({ user }: { user: UserPublic }) {
  const {
    data: accounts,
    error,
    isPending,
    isFetching,
    refetch,
  } = useQuery(accountsListAllOptions())
  const [adding, setAdding] = useState(false)
  // The account that the open form changes. No form is open when this is null.
  const [editing, setEditing] = useState<AccountPublic | null>(null)
  // The account that the open question deletes.
  const [deleting, setDeleting] = useState<AccountPublic | null>(null)
  // The account that the open dialog shares.
  const [sharing, setSharing] = useState<AccountPublic | null>(null)

  const addButton = (
    <Button onClick={() => setAdding(true)}>
      <Plus aria-hidden="true" />
      Add account
    </Button>
  )

  return (
    <section aria-labelledby="accounts-title" className="flex flex-col gap-4">
      <div className="flex min-h-8 items-center justify-between gap-4">
        <h2 id="accounts-title" className="font-heading text-xl font-semibold tracking-tight">
          Accounts
        </h2>
        {/* With no accounts, the text below has the button. The page then shows one action. */}
        {accounts && accounts.length > 0 && addButton}
      </div>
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
        <div className="flex flex-col items-center gap-4 rounded-xl border border-dashed bg-card p-8 text-center">
          <div className="flex flex-col gap-1">
            <p className="font-medium">You have no accounts.</p>
            <p className="text-sm text-muted-foreground">
              Add the first one, for example your current account or your cash.
            </p>
          </div>
          {addButton}
        </div>
      ) : (
        <ul aria-labelledby="accounts-title" className="divide-y rounded-xl border bg-card">
          {accounts.map((account) => (
            <AccountItem
              key={account.id}
              account={account}
              onShare={() => setSharing(account)}
              onEdit={() => setEditing(account)}
              onDelete={() => setDeleting(account)}
            />
          ))}
        </ul>
      )}
      <AddAccountDialog open={adding} onOpenChange={setAdding} />
      {editing && (
        <EditAccountDialog
          account={editing}
          open
          onOpenChange={(open) => {
            if (!open) setEditing(null)
          }}
        />
      )}
      {sharing && (
        <ShareAccountDialog
          account={sharing}
          user={user}
          open
          onOpenChange={(open) => {
            if (!open) setSharing(null)
          }}
        />
      )}
      {deleting && (
        <DeleteAccountDialog
          account={deleting}
          open
          onOpenChange={(open) => {
            if (!open) setDeleting(null)
          }}
        />
      )}
    </section>
  )
}
