import React from 'react'
import { ButtonGroup, ToggleButton } from 'react-bootstrap'

const CURRENCIES = ['CAD', 'USD']

const CurrencyToggle = ({ value, onChange }) => (
  <ButtonGroup size="sm" aria-label="Currency">
    {CURRENCIES.map((ccy) => (
      <ToggleButton
        key={ccy}
        id={`currency-${ccy}`}
        type="radio"
        variant="outline-primary"
        name="currency"
        value={ccy}
        checked={value === ccy}
        onChange={() => onChange(ccy)}
      >
        {ccy}
      </ToggleButton>
    ))}
  </ButtonGroup>
)

export default CurrencyToggle
