import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type SubmitEvent, useState } from 'react'

import type { AccountPublic, AccountType, AccountUpdate } from '@/api'
import { accountsListAllQueryKey, accountsUpdateMutation } from '@/api/@tanstack/react-query.gen'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { ACCOUNT_NAME_MAX_LENGTH, ACCOUNT_TYPE_NAMES, ACCOUNT_TYPES } from '@/lib/account-names'
import { saveFailureText } from '@/lib/api-error'
import { CURRENCIES } from '@/lib/currencies'

/** Make the text of the currency field: the code, and the name when the list has it. */
function currencyText(code: string): string {
  const currency = CURRENCIES.find((entry) => entry.code === code)
  return currency ? `${code} · ${currency.name}` : code
}

/** The form that changes an account. It calls `onSaved` after the list has the change. */
function EditAccountForm({ account, onSaved }: { account: AccountPublic; onSaved: () => void }) {
  const [name, setName] = useState(account.name)
  const [type, setType] = useState<AccountType>(account.type)

  const queryClient = useQueryClient()
  const update = useMutation({
    ...accountsUpdateMutation(),
    // Load the list again, and wait for it. So the list shows the change when the dialog
    // closes, with no reload of the page.
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: accountsListAllQueryKey() })
      onSaved()
    },
  })

  function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    // The backend keeps each value that the body does not have.
    const changes: AccountUpdate = {}
    if (name !== account.name) changes.name = name
    if (type !== account.type) changes.type = type
    if (Object.keys(changes).length === 0) {
      onSaved()
      return
    }
    update.mutate({ path: { account_id: account.id }, body: changes })
  }

  return (
    <form onSubmit={save} className="grid gap-4">
      <div className="grid gap-2">
        <Label htmlFor="edit-account-name">Name</Label>
        <Input
          id="edit-account-name"
          value={name}
          onChange={(event) => setName(event.target.value)}
          maxLength={ACCOUNT_NAME_MAX_LENGTH}
          autoComplete="off"
          required
          autoFocus
        />
      </div>
      <div className="grid gap-2">
        <Label htmlFor="edit-account-type">Type</Label>
        <NativeSelect
          id="edit-account-type"
          className="w-full"
          value={type}
          onChange={(event) => setType(event.target.value as AccountType)}
        >
          {ACCOUNT_TYPES.map((value) => (
            <NativeSelectOption key={value} value={value}>
              {ACCOUNT_TYPE_NAMES[value]}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>
      <div className="grid gap-2">
        <Label htmlFor="edit-account-currency">Currency</Label>
        {/* The amounts of an account are in its currency, so the backend refuses a change. */}
        <Input id="edit-account-currency" value={currencyText(account.currency)} disabled />
        <p className="text-xs text-muted-foreground">
          You cannot change the currency of an account.
        </p>
      </div>
      {update.isError && (
        <p role="alert" className="text-destructive">
          {saveFailureText(update.error)}
        </p>
      )}
      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline">
            Cancel
          </Button>
        </DialogClose>
        <Button type="submit" disabled={update.isPending}>
          {update.isPending ? 'Saving…' : 'Save'}
        </Button>
      </DialogFooter>
    </form>
  )
}

/** A dialog with the form that changes an account. The parent keeps the open state. */
export function EditAccountDialog({
  account,
  open,
  onOpenChange,
}: {
  account: AccountPublic
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {/* The content is in the page only while the dialog is open. So each time the dialog
          opens, the form has the values of the account. */}
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Edit the account</DialogTitle>
          <DialogDescription>Change the name or the type of {account.name}.</DialogDescription>
        </DialogHeader>
        <EditAccountForm account={account} onSaved={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  )
}
