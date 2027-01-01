import { describe, expect, it } from 'vitest'
import { buildPayload, emptyItem, toForm, toItems } from './formPayload'
import type { Invoice } from './types'

const invoice: Invoice = {
  supplier_name: 'Probe Gartenbau GbR',
  invoice_number: 'RE-2026-0001',
  invoice_date: '2026-04-25',
  due_date: null,
  net_amount: '1234.50',
  vat_rate: '19',
  vat_amount: '234.56',
  gross_amount: '1469.06',
  currency: 'EUR',
  iban: null,
  vat_id: null,
  line_items: [
    { description: 'Papier', quantity: '9', unit_price: '4.99', total_price: '44.91' },
  ],
}

describe('form round trip', () => {
  it('shows German formats in the form', () => {
    const form = toForm(invoice)
    expect(form.invoice_date).toBe('25.04.2026')
    expect(form.due_date).toBe('')
    expect(form.net_amount).toBe('1234,50')
    expect(toItems(invoice)[0].unit_price).toBe('4,99')
  })

  it('gives the same invoice back when nothing was edited', () => {
    const { payload, errors } = buildPayload(toForm(invoice), toItems(invoice))
    expect(errors).toEqual({})
    expect(payload).toEqual(invoice)
  })
})

describe('buildPayload', () => {
  it('converts what the user typed into backend formats', () => {
    const form = {
      ...toForm(invoice),
      net_amount: '1.000,00',
      invoice_date: '31.12.2026',
      iban: '  DE88000000009030148007 ',
    }
    const { payload } = buildPayload(form, [])
    expect(payload?.net_amount).toBe('1000.00')
    expect(payload?.invoice_date).toBe('2026-12-31')
    expect(payload?.iban).toBe('DE88000000009030148007')
  })

  it('reports invalid input instead of sending it', () => {
    const form = { ...toForm(invoice), net_amount: '12.34', due_date: '31.02.2026' }
    const items = [{ ...emptyItem, description: 'X', quantity: 'zwei' }]
    const { payload, errors } = buildPayload(form, items)
    expect(payload).toBeNull()
    expect(Object.keys(errors).sort()).toEqual(['due_date', 'item-0-quantity', 'net_amount'])
  })

  it('ignores empty line item rows but requires a description otherwise', () => {
    expect(buildPayload(toForm(invoice), [{ ...emptyItem }]).payload?.line_items).toEqual([])

    const { payload, errors } = buildPayload(toForm(invoice), [
      { ...emptyItem, total_price: '5,00' },
    ])
    expect(payload).toBeNull()
    expect(errors['item-0-description']).toBeTruthy()
  })

  it('turns cleared fields into null', () => {
    const form = { ...toForm(invoice), supplier_name: '   ', net_amount: '' }
    const { payload } = buildPayload(form, [])
    expect(payload?.supplier_name).toBeNull()
    expect(payload?.net_amount).toBeNull()
  })
})
