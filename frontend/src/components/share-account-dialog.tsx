import { useQuery } from '@tanstack/react-query'

import type { AccountMemberPublic, AccountPublic, UserPublic } from '@/api'
import { accountsListMembersOptions } from '@/api/@tanstack/react-query.gen'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ACCOUNT_ROLE_NAMES } from '@/lib/account-names'
import { saveFailureText } from '@/lib/api-error'

/** One member in the list. `isSelf` tells that the member is the person who looks. */
function MemberItem({ member, isSelf }: { member: AccountMemberPublic; isSelf: boolean }) {
  return (
    <li className="flex items-center gap-3 py-3">
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="flex gap-1.5 font-medium">
          {/* Google does not always send a name. Each member has an email. */}
          <span className="truncate">{member.name ?? member.email}</span>
          {isSelf && <span className="font-normal text-muted-foreground">(you)</span>}
        </span>
        {/* The email tells two people with the same name apart. */}
        {member.name && (
          <span className="truncate text-xs text-muted-foreground">{member.email}</span>
        )}
      </div>
      <span className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground">
        {ACCOUNT_ROLE_NAMES[member.role]}
      </span>
    </li>
  )
}

/** The members of an account. Each member can read the list. */
function MemberList({ account, user }: { account: AccountPublic; user: UserPublic }) {
  const {
    data: members,
    error,
    isPending,
    isError,
    isFetching,
    refetch,
  } = useQuery(accountsListMembersOptions({ path: { account_id: account.id } }))

  if (isPending) {
    return (
      <p role="status" className="text-muted-foreground">
        Loading the members…
      </p>
    )
  }
  if (isError) {
    return (
      <div className="flex flex-col items-start gap-3">
        {/* The schema gives no type to the error of this route. So the function that
            accepts each value makes the text. */}
        <p role="alert" className="text-destructive">
          {saveFailureText(error)}
        </p>
        <Button variant="outline" disabled={isFetching} onClick={() => refetch()}>
          Try again
        </Button>
      </div>
    )
  }
  return (
    <section aria-labelledby="members-title" className="flex flex-col">
      <h3 id="members-title" className="text-sm font-medium">
        Members
      </h3>
      <ul aria-labelledby="members-title" className="divide-y">
        {members.map((member) => (
          <MemberItem key={member.user_id} member={member} isSelf={member.user_id === user.id} />
        ))}
      </ul>
    </section>
  )
}

/**
 * A dialog that shows who can use an account. `user` is the person who is signed in.
 * The parent keeps the open state.
 */
export function ShareAccountDialog({
  account,
  user,
  open,
  onOpenChange,
}: {
  account: AccountPublic
  user: UserPublic
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {/* The content is in the page only while the dialog is open. So a closed dialog
          sends no request. */}
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Share {account.name}</DialogTitle>
          <DialogDescription>These people can use the account.</DialogDescription>
        </DialogHeader>
        <MemberList account={account} user={user} />
      </DialogContent>
    </Dialog>
  )
}
