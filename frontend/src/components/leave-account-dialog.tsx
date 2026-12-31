import { useMutation, useQueryClient } from '@tanstack/react-query'

import type { AccountPublic, UserPublic } from '@/api'
import {
  accountsListAllQueryKey,
  accountsRemoveMemberMutation,
} from '@/api/@tanstack/react-query.gen'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { saveFailureText } from '@/lib/api-error'

/**
 * The question, and the button that takes the person from the account. It calls `onLeft`
 * after the list of the accounts has no such account.
 */
function LeaveAccountQuestion({
  account,
  user,
  onLeft,
}: {
  account: AccountPublic
  user: UserPublic
  onLeft: () => void
}) {
  const queryClient = useQueryClient()
  const leave = useMutation({
    ...accountsRemoveMemberMutation(),
    // Load the accounts again, and wait for them. So the list does not show the account
    // when the dialog closes, with no reload of the page.
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: accountsListAllQueryKey() })
      onLeft()
    },
  })

  return (
    <>
      <AlertDialogHeader>
        <AlertDialogTitle>Leave {account.name}?</AlertDialogTitle>
        <AlertDialogDescription>
          You lose your access to the account. An owner can add you again.
        </AlertDialogDescription>
      </AlertDialogHeader>
      {leave.isError && (
        <p role="alert" className="text-sm text-destructive">
          {saveFailureText(leave.error)}
        </p>
      )}
      <AlertDialogFooter>
        <AlertDialogCancel>Cancel</AlertDialogCancel>
        {/* This is not the action button of the alert dialog, because that one closes the
            dialog at once. The dialog must stay open until the backend answers. */}
        <Button
          variant="destructive"
          disabled={leave.isPending}
          // A person leaves an account with the removal of their own user ID.
          onClick={() => leave.mutate({ path: { account_id: account.id, user_id: user.id } })}
        >
          {leave.isPending ? 'Leaving…' : 'Leave account'}
        </Button>
      </AlertDialogFooter>
    </>
  )
}

/**
 * A dialog that asks the person to confirm that they leave an account. `user` is the person
 * who is signed in. The parent keeps the open state, and `onLeft` tells it that the person
 * is not a member now.
 */
export function LeaveAccountDialog({
  account,
  user,
  open,
  onOpenChange,
  onLeft,
}: {
  account: AccountPublic
  user: UserPublic
  open: boolean
  onOpenChange: (open: boolean) => void
  onLeft: () => void
}) {
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent>
        <LeaveAccountQuestion
          account={account}
          user={user}
          onLeft={() => {
            onOpenChange(false)
            onLeft()
          }}
        />
      </AlertDialogContent>
    </AlertDialog>
  )
}
