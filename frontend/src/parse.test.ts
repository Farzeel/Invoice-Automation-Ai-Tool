import { describe, expect, it } from 'vitest'
import { parseGermanDate, parseGermanNumber, toGermanDate, toGermanNumber } from './parse'

describe('parseGermanNumber', () => {
  it.each([
    ['1.234,56', '1234.56'],
    ['1234,56', '1234.56'],
    ['44,91', '44.91'],
    ['19', '19'],
    ['1.234', '1234'], // in German a dot is a thousands separator
    ['1.234.567,8', '1234567.8'],
    ['-10,50', '-10.50'],
    ['53,44 €', '53.44'],
    ['  7 ', '7'],
  ])('converts %s to %s', (input, expected) => {
    expect(parseGermanNumber(input)).toEqual({ value: expected })
  })

  it('treats empty text as no value', () => {
    expect(parseGermanNumber('')).toEqual({ value: null })
    expect(parseGermanNumber('   ')).toEqual({ value: null })
  })

  it.each(['abc', '1,2,3', '12.34', '1.23,4', '1,234.56', '--5', '10,'])(
    'rejects %s',
    (input) => {
      const result = parseGermanNumber(input)
      expect(result.value).toBeNull()
      expect(result.error).toBeTruthy()
    },
  )
})

describe('parseGermanDate', () => {
  it('converts German dates to ISO', () => {
    expect(parseGermanDate('31.12.2026')).toEqual({ value: '2026-12-31' })
    expect(parseGermanDate('1.2.2026')).toEqual({ value: '2026-02-01' })
    expect(parseGermanDate('29.02.2028')).toEqual({ value: '2028-02-29' }) // leap year
  })

  it('accepts ISO dates and empty text', () => {
    expect(parseGermanDate('2026-05-01')).toEqual({ value: '2026-05-01' })
    expect(parseGermanDate('')).toEqual({ value: null })
  })

  it.each(['31.02.2026', '29.02.2027', '32.01.2026', '2026/05/01', '1.1.26', 'morgen'])(
    'rejects %s',
    (input) => {
      const result = parseGermanDate(input)
      expect(result.value).toBeNull()
      expect(result.error).toBeTruthy()
    },
  )
})

describe('display helpers', () => {
  it('shows backend values in German format', () => {
    expect(toGermanNumber('1234.56')).toBe('1234,56')
    expect(toGermanNumber(null)).toBe('')
    expect(toGermanDate('2026-12-31')).toBe('31.12.2026')
    expect(toGermanDate(null)).toBe('')
  })

  it('round-trips a value through display and parse', () => {
    expect(parseGermanNumber(toGermanNumber('1234.56')).value).toBe('1234.56')
    expect(parseGermanDate(toGermanDate('2026-04-25')).value).toBe('2026-04-25')
  })
})
