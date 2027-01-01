/**
 * German input handling. The user types 1.234,56 and 31.12.2026.
 * The backend only accepts 1234.56 and 2026-12-31, so we convert here,
 * as strings, never through floating point numbers.
 */

export type Parsed = { value: string | null; error?: string }

const NUMBER_ERROR = 'Use German format, for example 1.234,56'
const DATE_ERROR = 'Use the format DD.MM.YYYY, for example 31.12.2026'

/** "1.234,56" -> "1234.56". Empty text gives null. */
export function parseGermanNumber(text: string): Parsed {
  const cleaned = text.replace(/€|EUR/gi, '').replace(/[\s\u00a0]/g, '')
  if (cleaned === '') return { value: null }

  // either plain digits, or digits grouped by dots in blocks of three
  const match = /^(-?)(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?$/.exec(cleaned)
  if (!match) return { value: null, error: NUMBER_ERROR }

  const [, sign, whole, decimals] = match
  const digits = whole.replaceAll('.', '')
  return { value: `${sign}${digits}${decimals ? `.${decimals}` : ''}` }
}

/** "31.12.2026" -> "2026-12-31". An ISO date is accepted as it is. */
export function parseGermanDate(text: string): Parsed {
  const cleaned = text.trim()
  if (cleaned === '') return { value: null }

  const german = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(cleaned)
  const iso = /^(\d{4})-(\d{2})-(\d{2})$/.exec(cleaned)
  const parts = german
    ? { day: german[1], month: german[2], year: german[3] }
    : iso
      ? { day: iso[3], month: iso[2], year: iso[1] }
      : null
  if (!parts) return { value: null, error: DATE_ERROR }

  const year = Number(parts.year)
  const month = Number(parts.month)
  const day = Number(parts.day)
  const check = new Date(Date.UTC(year, month - 1, day))
  const real =
    check.getUTCFullYear() === year &&
    check.getUTCMonth() === month - 1 &&
    check.getUTCDate() === day
  if (!real) return { value: null, error: DATE_ERROR }

  return {
    value: `${parts.year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`,
  }
}

/** "1234.56" -> "1234,56" (shown in the form, no thousands dots). */
export function toGermanNumber(value: string | null): string {
  return value === null ? '' : value.replace('.', ',')
}

/** "2026-12-31" -> "31.12.2026" */
export function toGermanDate(value: string | null): string {
  return value === null ? '' : value.split('-').reverse().join('.')
}
