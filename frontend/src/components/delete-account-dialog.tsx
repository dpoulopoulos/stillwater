import { useMutation, useQueryClient } from '@tanstack/react-query'

import type { AccountPublic } from '@/api'
import { accountsDeleteMutation, accountsListAllQueryKey } from '@/api/@tanstack/react-query.gen'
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

/** The question, and the button that deletes the account. It calls `onDeleted` after the list has no such account. */
function DeleteAccountQuestion({
  account,
  onDeleted,
}: {
  account: AccountPublic
  onDeleted: () => void
}) {
  const queryClient = useQueryClient()
  const remove = useMutation({
    ...accountsDeleteMutation(),
    // Load the list again, and wait for it. So the list does not show the account when
    // the dialog closes, with no reload of the page.
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: accountsListAllQueryKey() })
      onDeleted()
    },
  })

  return (
    <>
      <AlertDialogHeader>
        <AlertDialogTitle>Delete {account.name}?</AlertDialogTitle>
        <AlertDialogDescription>
          The account goes for each member, not only for you. You cannot undo this.
        </AlertDialogDescription>
      </AlertDialogHeader>
      {remove.isError && (
        <p role="alert" className="text-sm text-destructive">
          {saveFailureText(remove.error)}
        </p>
      )}
      <AlertDialogFooter>
        <AlertDialogCancel>Cancel</AlertDialogCancel>
        {/* This is not the action button of the alert dialog, because that one closes the
            dialog at once. The dialog must stay open until the backend answers. */}
        <Button
          variant="destructive"
          disabled={remove.isPending}
          onClick={() => remove.mutate({ path: { account_id: account.id } })}
        >
          {remove.isPending ? 'Deleting…' : 'Delete account'}
        </Button>
      </AlertDialogFooter>
    </>
  )
}

/** A dialog that asks the person to confirm the delete of an account. The parent keeps the open state. */
export function DeleteAccountDialog({
  account,
  open,
  onOpenChange,
}: {
  account: AccountPublic
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent>
        <DeleteAccountQuestion account={account} onDeleted={() => onOpenChange(false)} />
      </AlertDialogContent>
    </AlertDialog>
  )
}
