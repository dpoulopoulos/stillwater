import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type SubmitEvent, useState } from 'react'

import type { AccountMemberPublic, AccountPublic, AccountRole, UserPublic } from '@/api'
import {
  accountsAddMemberMutation,
  accountsListMembersOptions,
  accountsListMembersQueryKey,
} from '@/api/@tanstack/react-query.gen'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { ACCOUNT_ROLE_NAMES, ACCOUNT_ROLE_TEXTS, ACCOUNT_ROLES } from '@/lib/account-names'
import { saveFailureText } from '@/lib/api-error'

/**
 * The form that gives a person access to an account. Only an owner sees it. The dialog
 * stays open after a save, so the owner sees the new member in the list.
 */
function AddMemberForm({ account }: { account: AccountPublic }) {
  const [email, setEmail] = useState('')
  // The role with the fewest rights is the first selection. So an owner does not give a
  // right by accident.
  const [role, setRole] = useState<AccountRole>('reader')

  const queryClient = useQueryClient()
  const add = useMutation({
    ...accountsAddMemberMutation(),
    // Load the members again, and wait for them. So the list shows the new member when
    // the form becomes empty.
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: accountsListMembersQueryKey({ path: { account_id: account.id } }),
      })
      setEmail('')
    },
  })

  function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    add.mutate({ path: { account_id: account.id }, body: { email, role } })
  }

  return (
    <form onSubmit={save} className="grid gap-3">
      <div className="flex items-end gap-2">
        <div className="grid min-w-0 flex-1 gap-2">
          <Label htmlFor="member-email">Email</Label>
          {/* Only a person who signed in before can become a member. The backend finds the
              person by this email. */}
          <Input
            id="member-email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="person@example.com"
            autoComplete="off"
            required
          />
        </div>
        <div className="grid gap-2">
          <Label htmlFor="member-role">Role</Label>
          <NativeSelect
            id="member-role"
            value={role}
            onChange={(event) => setRole(event.target.value as AccountRole)}
          >
            {ACCOUNT_ROLES.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {ACCOUNT_ROLE_NAMES[value]}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <Button type="submit" disabled={add.isPending}>
          {add.isPending ? 'Adding…' : 'Add'}
        </Button>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-0.5 text-xs text-muted-foreground">
        {ACCOUNT_ROLES.map((value) => (
          // A `div` around each pair is correct HTML, and `contents` keeps the two in the grid.
          <div key={value} className="contents">
            <dt className="font-medium">{ACCOUNT_ROLE_NAMES[value]}</dt>
            <dd>{ACCOUNT_ROLE_TEXTS[value]}</dd>
          </div>
        ))}
      </dl>
      {add.isError && (
        <p role="alert" className="text-destructive">
          {saveFailureText(add.error)}
        </p>
      )}
    </form>
  )
}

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

/** The members of an account. Each member can read the list. An owner also gets the form. */
function Members({ account, user }: { account: AccountPublic; user: UserPublic }) {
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

  // The list has the current role of the person. The account of the parent can be old,
  // for example after a different owner changed the role.
  const ownRole = members.find((member) => member.user_id === user.id)?.role ?? account.role
  // The backend lets only an owner add a member. So the other roles see no form.
  const isOwner = ownRole === 'owner'

  return (
    <>
      {isOwner && <AddMemberForm account={account} />}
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
    </>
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
          <DialogDescription>
            The members can use the account. Only an owner can add a member.
          </DialogDescription>
        </DialogHeader>
        <Members account={account} user={user} />
      </DialogContent>
    </Dialog>
  )
}
