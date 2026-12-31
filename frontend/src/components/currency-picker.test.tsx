import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { expect, test, vi } from 'vitest'

import { CurrencyPicker } from '@/components/currency-picker'

/** A picker that keeps its own value, as a form does. */
function Picker({ onChange }: { onChange?: (code: string) => void }) {
  const [value, setValue] = useState('')
  return (
    <CurrencyPicker
      aria-label="Currency"
      value={value}
      onChange={(code) => {
        setValue(code)
        onChange?.(code)
      }}
    />
  )
}

test('the picker asks for a currency when it has no value', () => {
  render(<Picker />)

  expect(screen.getByRole('combobox', { name: 'Currency' })).toHaveTextContent('Select a currency')
})

test('the picker shows the code and the name of its value', () => {
  render(<CurrencyPicker aria-label="Currency" value="EUR" onChange={() => {}} />)

  const picker = screen.getByRole('combobox', { name: 'Currency' })
  expect(picker).toHaveTextContent('EUR')
  expect(picker).toHaveTextContent('Euro')
})

test('the picker shows a code that is not in its list', () => {
  render(<CurrencyPicker aria-label="Currency" value="BHD" onChange={() => {}} />)

  expect(screen.getByRole('combobox', { name: 'Currency' })).toHaveTextContent('BHD')
})

test('the picker shows its list only after a click', async () => {
  render(<Picker />)
  expect(screen.queryByRole('option')).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('combobox', { name: 'Currency' }))

  expect(screen.getByRole('option', { name: /Euro/ })).toBeInTheDocument()
  expect(screen.getByRole('option', { name: /Japanese yen/ })).toBeInTheDocument()
})

test('the picker gives the code of the currency that the person selects', async () => {
  const onChange = vi.fn()
  render(<Picker onChange={onChange} />)

  await userEvent.click(screen.getByRole('combobox', { name: 'Currency' }))
  await userEvent.click(screen.getByRole('option', { name: /Japanese yen/ }))

  expect(onChange).toHaveBeenCalledExactlyOnceWith('JPY')
  // The list closes, and the picker shows the new value.
  expect(screen.queryByRole('option')).not.toBeInTheDocument()
  expect(screen.getByRole('combobox', { name: 'Currency' })).toHaveTextContent('JPY')
})

test('the search finds a currency by its name', async () => {
  render(<Picker />)

  await userEvent.click(screen.getByRole('combobox', { name: 'Currency' }))
  await userEvent.type(screen.getByPlaceholderText('Search for a currency'), 'swiss')

  expect(screen.getAllByRole('option')).toHaveLength(1)
  expect(screen.getByRole('option', { name: /CHF/ })).toBeInTheDocument()
})

test('the search finds a currency by its code', async () => {
  render(<Picker />)

  await userEvent.click(screen.getByRole('combobox', { name: 'Currency' }))
  await userEvent.type(screen.getByPlaceholderText('Search for a currency'), 'usd')

  expect(screen.getAllByRole('option')).toHaveLength(1)
  expect(screen.getByRole('option', { name: /United States dollar/ })).toBeInTheDocument()
})

test('the search tells when it finds no currency', async () => {
  render(<Picker />)

  await userEvent.click(screen.getByRole('combobox', { name: 'Currency' }))
  await userEvent.type(screen.getByPlaceholderText('Search for a currency'), 'zzz')

  expect(screen.queryByRole('option')).not.toBeInTheDocument()
  expect(screen.getByText('No currency found.')).toBeInTheDocument()
})
