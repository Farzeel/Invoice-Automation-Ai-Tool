import { parseGermanDate, parseGermanNumber, toGermanDate, toGermanNumber } from './parse'
import type { Parsed } from './parse'
import type { Invoice } from './types'

export const FIELDS = [
  { key: 'supplier_name', label: 'Supplier', kind: 'text' },
  { key: 'invoice_number', label: 'Invoice number', kind: 'text' },
  { key: 'invoice_date', label: 'Invoice date (DD.MM.YYYY)', kind: 'date' },
  { key: 'due_date', label: 'Due date (DD.MM.YYYY)', kind: 'date' },
  { key: 'net_amount', label: 'Net amount', kind: 'number' },
  { key: 'vat_rate', label: 'VAT rate (%)', kind: 'number' },
  { key: 'vat_amount', label: 'VAT amount', kind: 'number' },
  { key: 'gross_amount', label: 'Total', kind: 'number' },
  { key: 'currency', label: 'Currency', kind: 'text' },
  { key: 'iban', label: 'IBAN', kind: 'text' },
  { key: 'vat_id', label: 'VAT ID', kind: 'text' },
] as const

export type FieldKey = (typeof FIELDS)[number]['key']
export type Form = Record<FieldKey, string>
export type ItemForm = {
  description: string
  quantity: string
  unit_price: string
  total_price: string
}
export type FormErrors = Record<string, string>

export const emptyItem: ItemForm = {
  description: '',
  quantity: '',
  unit_price: '',
  total_price: '',
}

/** Invoice from the API -> text the user sees (German formats). */
export function toForm(invoice: Invoice): Form {
  const form = {} as Form
  for (const { key, kind } of FIELDS) {
    const value = invoice[key]
    form[key] =
      kind === 'date'
        ? toGermanDate(value)
        : kind === 'number'
          ? toGermanNumber(value)
          : (value ?? '')
  }
  return form
}

export function toItems(invoice: Invoice): ItemForm[] {
  return invoice.line_items.map((item) => ({
    description: item.description,
    quantity: toGermanNumber(item.quantity),
    unit_price: toGermanNumber(item.unit_price),
    total_price: toGermanNumber(item.total_price),
  }))
}

function emptyToNull(value: string): string | null {
  const trimmed = value.trim()
  return trimmed === '' ? null : trimmed
}

/**
 * Form text -> invoice for the API. Returns errors instead of sending
 * values the backend would reject. Error keys: the field name, or
 * "item-<index>-<field>" for line items.
 */
export function buildPayload(
  form: Form,
  items: ItemForm[],
): { payload: Invoice | null; errors: FormErrors } {
  const errors: FormErrors = {}
  const scalars = {} as Record<FieldKey, string | null>

  const convert = (kind: 'date' | 'number', text: string, errorKey: string): string | null => {
    const parsed: Parsed = kind === 'date' ? parseGermanDate(text) : parseGermanNumber(text)
    if (parsed.error) errors[errorKey] = parsed.error
    return parsed.value
  }

  for (const { key, kind } of FIELDS) {
    scalars[key] = kind === 'text' ? emptyToNull(form[key]) : convert(kind, form[key], key)
  }

  const line_items = items
    .map((item, index) => ({ item, index }))
    .filter(({ item }) => Object.values(item).some((value) => value.trim() !== ''))
    .map(({ item, index }) => {
      if (item.description.trim() === '') {
        errors[`item-${index}-description`] = 'Description is required'
      }
      return {
        description: item.description.trim(),
        quantity: convert('number', item.quantity, `item-${index}-quantity`),
        unit_price: convert('number', item.unit_price, `item-${index}-unit_price`),
        total_price: convert('number', item.total_price, `item-${index}-total_price`),
      }
    })

  if (Object.keys(errors).length > 0) return { payload: null, errors }
  return { payload: { ...scalars, line_items }, errors }
}
