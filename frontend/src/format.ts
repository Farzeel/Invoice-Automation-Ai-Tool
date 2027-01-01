export function formatMoney(value: string | null, currency: string | null): string {
  if (value === null) return '–'
  const amount = Number(value)
  if (currency && /^[A-Z]{3}$/.test(currency)) {
    return new Intl.NumberFormat('de-DE', { style: 'currency', currency }).format(amount)
  }
  return new Intl.NumberFormat('de-DE', { minimumFractionDigits: 2 }).format(amount)
}

export function formatNumber(value: string | null): string {
  return value === null ? '–' : Number(value).toLocaleString('de-DE')
}

export function formatDate(value: string | null): string {
  return value === null ? '–' : value.split('-').reverse().join('.')
}