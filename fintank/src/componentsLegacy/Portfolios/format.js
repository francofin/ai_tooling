/** Display helpers for the review components. The files carry "inf" where a ratio has no denominator. */

export const titleCase = (key) => String(key).replace(/_/g, ' ')

export const isInf = (value) => value === 'inf' || value === '-inf'

export const isMissing = (value) => value === null || value === undefined || Number.isNaN(value)

export const formatValue = (value, digits = 2) => {
  if (value === 'inf') return '∞'
  if (value === '-inf') return '-∞'
  if (isMissing(value) || value === '') return '—'
  if (typeof value === 'boolean') return value ? 'yes' : 'no'
  if (typeof value === 'number') return value.toFixed(digits)
  if (Array.isArray(value)) return value.map((item) => formatValue(item, digits)).join(', ')
  if (typeof value === 'object') {
    return Object.entries(value)
      .map(([key, item]) => `${titleCase(key)} ${formatValue(item, digits)}`)
      .join(', ')
  }
  return String(value)
}

export const formatPct = (value, digits = 1) => {
  if (isInf(value)) return formatValue(value)
  if (isMissing(value) || typeof value !== 'number') return '—'
  return `${(value * 100).toFixed(digits)}%`
}

/** A finite stand-in so "inf" sorts above every number (useSortedTable skips real Infinity). */
export const sortableNumber = (value) => {
  if (value === 'inf') return Number.MAX_VALUE
  if (value === '-inf') return -Number.MAX_VALUE
  if (typeof value === 'boolean') return value ? 1 : 0
  return value
}

export const VERDICT_VARIANT = { pass: 'success', warn: 'warning', fail: 'danger' }
