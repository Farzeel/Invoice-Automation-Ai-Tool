import { describe, expect, it } from 'vitest'
import { formatDate, formatMoney, formatNumber } from './format'

// Intl uses a non-breaking space before the euro sign
const plain = (text: string) => text.replace(/\u00a0/g, ' ')

describe('formatMoney', () => {
  it('uses the German format with the currency', () => {
    expect(plain(formatMoney('1234.5', 'EUR'))).toBe('1.234,50 €')
    expect(plain(formatMoney('53.44', 'EUR'))).toBe('53,44 €')
  })

  it('falls back to a plain number without a valid currency', () => {
    expect(formatMoney('1234.5', null)).toBe('1.234,50')
    expect(formatMoney('10', 'euro')).toBe('10,00')
  })

  it('shows a dash for a missing value', () => {
    expect(formatMoney(null, 'EUR')).toBe('–')
  })
})

describe('formatNumber and formatDate', () => {
  it('formats numbers with a decimal comma', () => {
    expect(formatNumber('19')).toBe('19')
    expect(formatNumber('2.5')).toBe('2,5')
    expect(formatNumber(null)).toBe('–')
  })

  it('turns ISO dates into German dates', () => {
    expect(formatDate('2026-12-31')).toBe('31.12.2026')
    expect(formatDate(null)).toBe('–')
  })
})
