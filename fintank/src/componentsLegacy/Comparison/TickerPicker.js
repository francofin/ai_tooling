import React, { useMemo, useRef, useState } from 'react'
import { Badge, Button, Form, ListGroup } from 'react-bootstrap'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faXmark } from '@fortawesome/free-solid-svg-icons'
import { useStockNames } from '@hooks/useStockNames'
import { useFundSymbols } from '@hooks/useFundSymbols'
import { rankSuggestions } from '@utils/tickerSearch.mjs'
import { MAX_SYMBOLS } from '@utils/technicalSpec'

const MAX_SUGGESTIONS = 8

/**
 * Autocomplete plus chips, capped at MAX_SYMBOLS and deduplicated.
 *
 * Uses the public `useStockNames` (/all-stock-names/), not `useSymbolSearch`,
 * whose endpoint is IsAuthenticated -- this page is public.
 *
 * The page this replaces stored a whole suggestion *object* when the user
 * pressed Enter and `item['symbol']` when they clicked, so keyboard and mouse
 * produced different types; and it re-filtered the entire universe on every
 * keystroke with no memo and no cap. One selection path and a memo fix both.
 *
 * `source="funds"` searches the fund finder's own symbol list instead
 * (/fund-finder/symbols/): every symbol a fund query can resolve, including
 * listings the hand-filled Stock table lacks. Suggestions are ranked by
 * rankSuggestions so the company you mean comes first.
 *
 * `onChange` is invoked with React's functional-update form (a function of
 * the previous symbols, not the next array) so the cap and dedup checks
 * always run against current state -- wire it directly to a `useState`
 * setter, never to a wrapper that assumes it always receives an array.
 */
const TickerPicker = ({
  symbols,
  onChange,
  max = MAX_SYMBOLS,
  label = 'Compare tickers',
  id = 'ticker-search',
  source = 'stocks',
}) => {
  // /all-stock-names/ returns { stocks: [...] }, not a bare array -- reading
  // `data` directly would make every isArray check false and the autocomplete
  // would silently never suggest anything.
  const { data: stockNames } = useStockNames()
  const { data: fundSymbols } = useFundSymbols(source === 'funds')
  const universe = source === 'funds' ? fundSymbols?.symbols : stockNames?.stocks
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const inputRef = useRef(null)
  const full = symbols.length >= max

  const suggestions = useMemo(
    () => rankSuggestions(universe, query, { exclude: symbols, limit: MAX_SUGGESTIONS }),
    [query, universe, symbols],
  )

  const add = (item) => {
    const symbol = (item?.symbol ?? '').toUpperCase()
    if (!symbol) return
    onChange((prev) => (prev.length >= max || prev.includes(symbol) ? prev : [...prev, symbol]))
    setQuery('')
    setActive(0)
  }

  const remove = (symbol) => onChange((prev) => prev.filter((s) => s !== symbol))

  const onKeyDown = (event) => {
    if (!suggestions.length) return
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setActive((i) => Math.min(i + 1, suggestions.length - 1))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive((i) => Math.max(i - 1, 0))
    } else if (event.key === 'Home') {
      event.preventDefault()
      setActive(0)
    } else if (event.key === 'End') {
      event.preventDefault()
      setActive(suggestions.length - 1)
    } else if (event.key === 'Enter') {
      event.preventDefault()
      add(suggestions[active])
    } else if (event.key === 'Escape') {
      setQuery('')
      setActive(0)
    }
  }

  return (
    <div className="ticker-picker">
      <Form.Label htmlFor={id}>{label}</Form.Label>
      <Form.Control
        id={id}
        ref={inputRef}
        role="combobox"
        aria-expanded={suggestions.length > 0}
        aria-controls={`${id}-suggestions`}
        aria-activedescendant={suggestions.length ? `${id}-option-${active}` : undefined}
        aria-autocomplete="list"
        autoComplete="off"
        disabled={full}
        placeholder={full ? `Maximum ${max} tickers` : 'Search a ticker'}
        value={query}
        onChange={(event) => {
          setQuery(event.target.value)
          setActive(0)
        }}
        onKeyDown={onKeyDown}
      />

      {suggestions.length > 0 && (
        <ListGroup id={`${id}-suggestions`} role="listbox" className="mt-1 shadow-sm">
          {suggestions.map((item, index) => (
            <ListGroup.Item
              key={item.symbol}
              id={`${id}-option-${index}`}
              role="option"
              aria-selected={index === active}
              action
              active={index === active}
              onMouseEnter={() => setActive(index)}
              onClick={() => add(item)}
            >
              <strong>{item.symbol}</strong> <span className="text-muted small">{item.name}</span>
            </ListGroup.Item>
          ))}
        </ListGroup>
      )}

      <div className="d-flex flex-wrap gap-2 mt-3">
        {symbols.map((symbol) => (
          <Badge key={symbol} bg="light" text="dark" className="d-flex align-items-center gap-1">
            {symbol}
            <Button
              variant="link"
              size="sm"
              className="p-0 lh-1"
              aria-label={`Remove ${symbol}`}
              onClick={() => remove(symbol)}
            >
              <FontAwesomeIcon icon={faXmark} />
            </Button>
          </Badge>
        ))}
      </div>
    </div>
  )
}

export default TickerPicker
