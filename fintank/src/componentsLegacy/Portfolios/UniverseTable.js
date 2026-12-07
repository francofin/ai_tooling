import React, { useMemo, useState } from 'react'
import { Button, ButtonGroup, Card, Table } from 'react-bootstrap'

import SortableHeaderCell from '@componentsLegacy/Table/SortableHeaderCell'
import TablePager from '@componentsLegacy/Table/TablePager'
import { useSortedTable } from '@hooks/useSortedTable'

import NotInBuild from './NotInBuild'
import { formatValue, sortableNumber, titleCase } from './format'

/** Every key found under row[field] across the rows, in first-seen order. */
const nestedKeysOf = (rows, field) => {
  const keys = []
  rows.forEach((row) => Object.keys(row[field] || {}).forEach((key) => !keys.includes(key) && keys.push(key)))
  return keys
}

const Flag = ({ value }) =>
  value === null || value === undefined ? (
    <span className="text-muted">—</span>
  ) : (
    <span className={value ? 'text-success' : 'text-danger'}>{value ? '✓' : '✗'}</span>
  )

/** One country's rows. Component and flag columns are named by whatever keys the file carries. */
const CountryTable = ({ rows }) => {
  const componentKeys = useMemo(() => nestedKeysOf(rows, 'components'), [rows])
  const flagKeys = useMemo(() => nestedKeysOf(rows, 'flags'), [rows])

  const columns = useMemo(
    () => [
      { key: 'rank', label: 'Rank', type: 'number' },
      { key: 'symbol', label: 'Symbol', type: 'string' },
      { key: 'name', label: 'Name', type: 'string' },
      { key: 'sector', label: 'Sector', type: 'string' },
      { key: 'score', label: 'Score', type: 'number' },
      ...componentKeys.map((key) => ({ key: `c_${key}`, label: titleCase(key), type: 'number' })),
      ...flagKeys.map((key) => ({ key: `f_${key}`, label: titleCase(key), type: 'number' })),
      { key: 'held', label: 'Held', type: 'number' },
    ],
    [componentKeys, flagKeys],
  )

  // Sortable copies: "inf" becomes a finite stand-in so it orders above every number.
  const data = useMemo(
    () =>
      rows.map((row) => {
        const flat = { ...row }
        componentKeys.forEach((key) => {
          flat[`c_${key}`] = sortableNumber(row.components?.[key])
        })
        flagKeys.forEach((key) => {
          flat[`f_${key}`] = sortableNumber(row.flags?.[key])
        })
        flat.held = sortableNumber(row.held)
        flat.rank = sortableNumber(row.rank)
        flat.score = sortableNumber(row.score)
        return flat
      }),
    [rows, componentKeys, flagKeys],
  )

  const table = useSortedTable(data, columns, { initialSortKey: 'rank', initialRowsPerPage: 25 })
  const rawByIndex = useMemo(() => new Map(rows.map((row) => [row.symbol, row])), [rows])

  return (
    <>
      <div className="table-responsive">
        <Table size="sm" className="align-middle fs-13px">
          <thead>
            <tr>
              {columns.map((column) => (
                <SortableHeaderCell
                  key={column.key}
                  column={column}
                  ariaSort={table.ariaSortFor(column.key)}
                  onSort={table.requestSort}
                />
              ))}
            </tr>
          </thead>
          <tbody>
            {table.pageRows.map((sorted) => {
              const row = rawByIndex.get(sorted.symbol) || sorted
              return (
                <tr key={row.symbol} className={row.held ? 'table-primary' : ''}>
                  <td>{formatValue(row.rank, 0)}</td>
                  <td>{row.symbol}</td>
                  <td>{row.name}</td>
                  <td>{row.sector}</td>
                  <td>{formatValue(row.score, 3)}</td>
                  {componentKeys.map((key) => (
                    <td key={key}>{formatValue(row.components?.[key], 3)}</td>
                  ))}
                  {flagKeys.map((key) => (
                    <td key={`f_${key}`}>
                      <Flag value={row.flags?.[key]} />
                    </td>
                  ))}
                  <td>{row.held ? '●' : ''}</td>
                </tr>
              )
            })}
          </tbody>
        </Table>
      </div>
      <TablePager
        page={table.page}
        pageCount={table.pageCount}
        onPageChange={table.setPage}
        rowsPerPage={table.rowsPerPage}
        onRowsPerPageChange={table.setRowsPerPage}
        rangeStart={table.rangeStart}
        rangeEnd={table.rangeEnd}
        totalRows={table.totalRows}
        label="names"
      />
    </>
  )
}

const UniverseTable = ({ universe }) => {
  const [country, setCountry] = useState(null)

  const byCountry = useMemo(() => {
    const groups = {}
    ;(universe?.rows || []).forEach((row) => {
      groups[row.country] = groups[row.country] || []
      groups[row.country].push(row)
    })
    return groups
  }, [universe])

  if (!universe?.rows) return <NotInBuild title="Universe" file="universe.json" />

  const countries = Object.keys(byCountry)
  const active = byCountry[country] ? country : countries[0]

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <div className="d-flex justify-content-between align-items-center mb-2">
          <h5 className="mb-0">Universe{universe.as_of ? ` as of ${universe.as_of}` : ''}</h5>
          <ButtonGroup size="sm">
            {countries.map((code) => (
              <Button
                key={code}
                variant={code === active ? 'primary' : 'outline-primary'}
                onClick={() => setCountry(code)}
              >
                {code} ({byCountry[code].length})
              </Button>
            ))}
          </ButtonGroup>
        </div>
        {active ? <CountryTable key={active} rows={byCountry[active]} /> : <p className="text-muted mb-0">No rows.</p>}
      </Card.Body>
    </Card>
  )
}

export default UniverseTable
