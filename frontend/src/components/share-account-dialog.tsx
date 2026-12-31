import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { UserMinus } from 'lucide-react'
import { type SubmitEvent, useState } from 'react'

import type { AccountMemberPublic, AccountPublic, AccountRole, UserPublic } from '@/api'
import {
  accountsAddMemberMutation,
  accountsListAllQueryKey,
  accountsListMembersOptions,
  accountsListMembersQueryKey,
  accountsRemoveMemberMutation,
  accountsUpdateMemberMutation,
} from '@/api/@tanstack/react-query.gen'
import { LeaveAccountDialog } from '@/components/leave-account-dialog'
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

/**
 * One member in the list. `isSelf` tells that the member is the person who looks. An owner
 * gets the controls: `onRoleChange` gives the member a new role, and `onRemove` takes the
 * access from the member. `onLeave` opens the question for the person who leaves. `role` is
 * the role that the row shows.
 */
function MemberItem({
  member,
  role,
  isSelf,
  canManage,
  disabled,
  onRoleChange,
  onRemove,
  onLeave,
}: {
  member: AccountMemberPublic
  role: AccountRole
  isSelf: boolean
  canManage: boolean
  disabled: boolean
  onRoleChange: (role: AccountRole) => void
  onRemove: () => void
  onLeave: () => void
}) {
  // Google does not always send a name. Each member has an email.
  const label = member.name ?? member.email
  return (
    <li className="flex items-center gap-3 py-3">
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="flex gap-1.5 font-medium">
          <span className="truncate">{label}</span>
          {isSelf && <span className="font-normal text-muted-foreground">(you)</span>}
        </span>
        {/* The email tells two people with the same name apart. */}
        {member.name && (
          <span className="truncate text-xs text-muted-foreground">{member.email}</span>
        )}
      </div>
      {canManage ? (
        // The member is in the label, so a screen reader tells the controls of two
        // members apart.
        <NativeSelect
          size="sm"
          aria-label={`Role of ${label}`}
          value={role}
          disabled={disabled}
          onChange={(event) => onRoleChange(event.target.value as AccountRole)}
        >
          {ACCOUNT_ROLES.map((value) => (
            <NativeSelectOption key={value} value={value}>
              {ACCOUNT_ROLE_NAMES[value]}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      ) : (
        <span className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground">
          {ACCOUNT_ROLE_NAMES[role]}
        </span>
      )}
      {isSelf ? (
        // Each member can leave, with each role.
        <Button variant="outline" size="sm" disabled={disabled} onClick={onLeave}>
          Leave
        </Button>
      ) : (
        canManage && (
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={`Remove ${label}`}
            title="Remove"
            disabled={disabled}
            onClick={onRemove}
          >
            <UserMinus aria-hidden="true" />
          </Button>
        )
      )}
    </li>
  )
}

/**
 * The list of the members. An owner also gets the form, and the controls of each member.
 * Each member can leave, and `onLeft` tells that the person who looks did so.
 */
function MemberList({
  account,
  user,
  members,
  onLeft,
}: {
  account: AccountPublic
  user: UserPublic
  members: AccountMemberPublic[]
  onLeft: () => void
}) {
  // The question that lets the person leave is open.
  const [leaving, setLeaving] = useState(false)

  const queryClient = useQueryClient()
  const membersKey = accountsListMembersQueryKey({ path: { account_id: account.id } })

  const update = useMutation({
    ...accountsUpdateMemberMutation(),
    // Load the members again, and wait for them. So the row shows the role that the
    // backend has.
    onSuccess: async (_member, { path }) => {
      const loads = [queryClient.invalidateQueries({ queryKey: membersKey })]
      // The list of the accounts shows the role of the person who looks.
      if (path.user_id === user.id) {
        loads.push(queryClient.invalidateQueries({ queryKey: accountsListAllQueryKey() }))
      }
      await Promise.all(loads)
    },
  })
  const remove = useMutation({
    ...accountsRemoveMemberMutation(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: membersKey }),
  })

  // The list has the current role of the person. The account of the parent can be old,
  // for example after the person took a lower role.
  const ownRole = members.find((member) => member.user_id === user.id)?.role ?? account.role
  // The backend lets only an owner add, change and remove a member. So the other roles
  // see no form and no controls.
  const isOwner = ownRole === 'owner'
  // One change at a time. The second one waits for the answer to the first.
  const busy = update.isPending || remove.isPending
  const failure = update.isError ? update.error : remove.isError ? remove.error : undefined

  /** Give the role that the row of a member shows. */
  function shownRole(member: AccountMemberPublic): AccountRole {
    // While the backend saves a change, the row shows the new role.
    const saving = update.isPending && update.variables.path.user_id === member.user_id
    return saving ? update.variables.body.role : member.role
  }

  return (
    <>
      {isOwner && <AddMemberForm account={account} />}
      <section aria-labelledby="members-title" className="flex flex-col">
        <h3 id="members-title" className="text-sm font-medium">
          Members
        </h3>
        <ul aria-labelledby="members-title" className="divide-y">
          {members.map((member) => {
            const path = { account_id: account.id, user_id: member.user_id }
            return (
              <MemberItem
                key={member.user_id}
                member={member}
                role={shownRole(member)}
                isSelf={member.user_id === user.id}
                canManage={isOwner}
                disabled={busy}
                onRoleChange={(role) => {
                  // The message of an earlier failure is not true for this change.
                  remove.reset()
                  update.mutate({ path, body: { role } })
                }}
                onRemove={() => {
                  update.reset()
                  remove.mutate({ path })
                }}
                onLeave={() => setLeaving(true)}
              />
            )
          })}
        </ul>
        {failure !== undefined && (
          <p role="alert" className="text-destructive">
            {saveFailureText(failure)}
          </p>
        )}
      </section>
      <LeaveAccountDialog
        account={account}
        user={user}
        open={leaving}
        onOpenChange={setLeaving}
        onLeft={onLeft}
      />
    </>
  )
}

/**
 * The members of an account, from the backend. Each member can read the list. `onLeft`
 * tells that the person who looks is not a member now.
 */
function Members({
  account,
  user,
  onLeft,
}: {
  account: AccountPublic
  user: UserPublic
  onLeft: () => void
}) {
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
  return <MemberList account={account} user={user} members={members} onLeft={onLeft} />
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
            The members can use the account. Only an owner can add, change or remove a member.
          </DialogDescription>
        </DialogHeader>
        {/* A person who left cannot read the members. So the dialog closes. */}
        <Members account={account} user={user} onLeft={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  )
}
