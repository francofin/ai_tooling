const GREY = '#e9ecef'
const BUILD_ID_RE = /^\d{8}-\d{4}$/
const PID_RE = /^[a-z0-9_]{1,40}$/
const MAX_COMPARE = 4

const isNum = (v) => typeof v === 'number' && Number.isFinite(v)
const rows = (research) => (Array.isArray(research?.grid) ? research.grid : [])

export const gridParams = (research) => Object.keys(research?.chosen || {})

export const gridMetrics = (research) => {
  const params = new Set(gridParams(research))
  const seen = new Set()
  for (const row of rows(research)) {
    for (const [k, v] of Object.entries(row || {})) {
      if (!params.has(k) && isNum(v)) seen.add(k)
    }
  }
  return [...seen]
}

export const pivotGrid = (grid, xKey, yKey, metric, fixed = {}) => {
  const matching = (grid || []).filter((r) => Object.entries(fixed || {}).every(([k, v]) => r[k] === v))
  const sortNum = (a, b) => a - b
  const x = [...new Set(matching.map((r) => r[xKey]))].sort(sortNum)
  const y = [...new Set(matching.map((r) => r[yKey]))].sort(sortNum)
  const values = y.map(() => x.map(() => null))
  for (const r of matching) {
    const v = r[metric]
    values[y.indexOf(r[yKey])][x.indexOf(r[xKey])] = isNum(v) ? v : null
  }
  return { x, y, values }
}

export const finiteRange = (matrix) => {
  let min = null
  let max = null
  for (const row of matrix || []) {
    for (const v of row || []) {
      if (!isNum(v)) continue
      if (min === null || v < min) min = v
      if (max === null || v > max) max = v
    }
  }
  return { min, max }
}

const mix = (a, b, t) => Math.round(a + (b - a) * t)
const rgb = (c) => `rgb(${c[0]}, ${c[1]}, ${c[2]})`
const WHITE = [255, 255, 255]
const RED = [220, 53, 69]
const GREEN = [40, 167, 69]
const SEQ_LOW = [235, 245, 251]
const SEQ_HIGH = [8, 81, 156]
const blend = (from, to, t) => rgb(from.map((c, i) => mix(c, to[i], t)))

export const heatColor = (value, min, max, diverging) => {
  if (!isNum(value)) return GREY
  if (diverging) {
    const scale = Math.max(Math.abs(isNum(min) ? min : 0), Math.abs(isNum(max) ? max : 0))
    const t = scale > 0 ? Math.min(Math.abs(value) / scale, 1) : 0
    return blend(WHITE, value < 0 ? RED : GREEN, t)
  }
  const span = isNum(min) && isNum(max) ? max - min : 0
  const t = span > 0 ? Math.min(Math.max((value - min) / span, 0), 1) : 0.5
  return blend(SEQ_LOW, SEQ_HIGH, t)
}

export const drawdownSeries = (values) => {
  let peak = null
  return (values || []).map((v) => {
    if (!isNum(v)) return null
    if (peak === null || v > peak) peak = v
    return peak ? v / peak - 1 : null
  })
}

export const yearlyRows = (objByName) => {
  const names = Object.keys(objByName || {})
  const years = [...new Set(names.flatMap((n) => Object.keys(objByName[n] || {})))].sort((a, b) => Number(a) - Number(b))
  return {
    years,
    rows: years.map((year) => {
      const row = { year }
      for (const n of names) {
        const v = objByName[n]?.[year]
        row[n] = isNum(v) ? v : null
      }
      return row
    }),
  }
}

export const holdingsOverlap = (listA, listB, key = 'symbol') => {
  const keys = (l) => [...new Set((l || []).map((r) => r?.[key]).filter((k) => k !== undefined && k !== null))]
  const a = keys(listA)
  const b = new Set(keys(listB))
  const inA = new Set(a)
  return {
    both: a.filter((k) => b.has(k)),
    onlyA: a.filter((k) => !b.has(k)),
    onlyB: [...b].filter((k) => !inA.has(k)),
  }
}

export const parseCompareQuery = (query) => {
  const raw = query?.b
  const list = Array.isArray(raw) ? raw : raw ? [raw] : []
  const out = []
  const seen = new Set()
  for (const entry of list) {
    if (typeof entry !== 'string') continue
    const parts = entry.split('/')
    if (parts.length !== 2) continue
    const [pid, buildId] = parts
    if (!PID_RE.test(pid) || !BUILD_ID_RE.test(buildId)) continue
    const id = `${pid}/${buildId}`
    if (seen.has(id)) continue
    seen.add(id)
    out.push({ pid, buildId })
    if (out.length === MAX_COMPARE) break
  }
  return out
}

export const researchParts = (research) => {
  const r = research || {}
  const cash = r.trading?.annual_mean_cash
  return {
    grid: rows(r).length > 0,
    trading: !!r.trading,
    netVsGross: !!r.net_vs_gross,
    cash: !!cash && Object.keys(cash).length > 0,
  }
}
