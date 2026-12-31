import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type SubmitEvent, useState } from 'react'

import type { AccountType } from '@/api'
import { accountsCreateMutation, accountsListAllQueryKey } from '@/api/@tanstack/react-query.gen'
import { CurrencyPicker } from '@/components/currency-picker'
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
import { ACCOUNT_TYPE_NAMES } from '@/lib/account-names'
import { ApiError } from '@/lib/api-error'

/** The types in the order of the form. The most usual one is first. */
const TYPES: AccountType[] = ['current', 'savings', 'cash', 'credit_card']

/** The backend refuses a longer name. */
const NAME_MAX_LENGTH = 100

/** Make the text for a save that failed. */
function saveFailureText(error: unknown): string {
  // The backend refused the values, and its message tells the reason.
  if (error instanceof ApiError && error.status !== undefined && error.status < 500) {
    return error.message
  }
  // No answer came, or the backend failed. The message of such an error is not for a person.
  return 'The server does not answer. Try again in a moment.'
}

/** The form that makes an account. It calls `onSaved` after the list has the new account. */
function AddAccountForm({ onSaved }: { onSaved: () => void }) {
  const [name, setName] = useState('')
  const [type, setType] = useState<AccountType>('current')
  const [currency, setCurrency] = useState('')
  // The browser checks the name. It cannot check the currency, which is not an input.
  const [currencyMissing, setCurrencyMissing] = useState(false)

  const queryClient = useQueryClient()
  const create = useMutation({
    ...accountsCreateMutation(),
    // Load the list again, and wait for it. So the list shows the new account when the
    // dialog closes, with no reload of the page.
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: accountsListAllQueryKey() })
      onSaved()
    },
  })

  function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (currency === '') {
      setCurrencyMissing(true)
      return
    }
    create.mutate({ body: { name, type, currency } })
  }

  const failure = currencyMissing
    ? 'Select a currency.'
    : create.isError
      ? saveFailureText(create.error)
      : undefined

  return (
    <form onSubmit={save} className="grid gap-4">
      <div className="grid gap-2">
        <Label htmlFor="account-name">Name</Label>
        <Input
          id="account-name"
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder="For example, Everyday"
          maxLength={NAME_MAX_LENGTH}
          autoComplete="off"
          required
          autoFocus
        />
      </div>
      <div className="grid gap-2">
        <Label htmlFor="account-type">Type</Label>
        <NativeSelect
          id="account-type"
          className="w-full"
          value={type}
          onChange={(event) => setType(event.target.value as AccountType)}
        >
          {TYPES.map((value) => (
            <NativeSelectOption key={value} value={value}>
              {ACCOUNT_TYPE_NAMES[value]}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>
      <div className="grid gap-2">
        <Label htmlFor="account-currency">Currency</Label>
        <CurrencyPicker
          id="account-currency"
          value={currency}
          aria-invalid={currencyMissing}
          onChange={(code) => {
            setCurrency(code)
            setCurrencyMissing(false)
          }}
        />
        <p className="text-xs text-muted-foreground">
          You cannot change the currency of an account later.
        </p>
      </div>
      {failure && (
        <p role="alert" className="text-destructive">
          {failure}
        </p>
      )}
      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline">
            Cancel
          </Button>
        </DialogClose>
        <Button type="submit" disabled={create.isPending}>
          {create.isPending ? 'Saving…' : 'Add account'}
        </Button>
      </DialogFooter>
    </form>
  )
}

/** A dialog with the form that makes an account. The parent keeps the open state. */
export function AddAccountDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {/* The content is in the page only while the dialog is open. So each time the dialog
          opens, the form is empty. */}
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add an account</DialogTitle>
          <DialogDescription>An account is a place that holds your money.</DialogDescription>
        </DialogHeader>
        <AddAccountForm onSaved={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  )
}
