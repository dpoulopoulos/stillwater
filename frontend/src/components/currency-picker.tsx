import { ChevronsUpDown } from 'lucide-react'
import { type ComponentProps, useState } from 'react'

import { Button } from '@/components/ui/button'
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from '@/components/ui/command'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { CURRENCIES } from '@/lib/currencies'

type CurrencyPickerProps = Omit<ComponentProps<typeof Button>, 'value' | 'onChange'> & {
  /** The code of the selected currency. An empty text means that no currency is selected. */
  value: string
  /** The picker calls this with the code of the currency that the person selects. */
  onChange: (code: string) => void
}

/**
 * Tell the list if an entry agrees with the search: 1 for yes, 0 for no. The list by default
 * also finds an entry that has the letters of the search with other letters between them.
 * That finds many currencies for a short search, so this rule wants the letters together.
 */
function containsSearch(entry: string, search: string): number {
  return entry.toLowerCase().includes(search.trim().toLowerCase()) ? 1 : 0
}

/**
 * A field for a currency: a button that opens a list with a search field. The other props
 * go to the button, so a label can point to it with an `id`.
 */
export function CurrencyPicker({ value, onChange, ...props }: CurrencyPickerProps) {
  const [open, setOpen] = useState(false)
  const selected = CURRENCIES.find((currency) => currency.code === value)

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="outline"
          role="combobox"
          aria-expanded={open}
          className="w-full justify-between font-normal"
          {...props}
        >
          {value === '' ? (
            <span className="text-muted-foreground">Select a currency</span>
          ) : (
            <span className="flex min-w-0 gap-2">
              <span className="font-medium">{value}</span>
              {selected && <span className="truncate text-muted-foreground">{selected.name}</span>}
            </span>
          )}
          <ChevronsUpDown aria-hidden="true" className="opacity-50" />
        </Button>
      </PopoverTrigger>
      {/* The list is as wide as the button. */}
      <PopoverContent align="start" className="w-(--radix-popover-trigger-width) min-w-64 p-0">
        <Command filter={containsSearch}>
          <CommandInput placeholder="Search for a currency" />
          <CommandList>
            <CommandEmpty>No currency found.</CommandEmpty>
            <CommandGroup>
              {CURRENCIES.map((currency) => (
                <CommandItem
                  key={currency.code}
                  // The search looks at this text, so it finds a code and a name.
                  value={`${currency.code} ${currency.name}`}
                  data-checked={currency.code === value}
                  onSelect={() => {
                    onChange(currency.code)
                    setOpen(false)
                  }}
                >
                  <span className="w-10 font-medium">{currency.code}</span>
                  <span className="text-muted-foreground">{currency.name}</span>
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  )
}
