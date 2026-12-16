import React, { useState } from 'react'
import EarningsNoteModal from '@componentsLegacy/StockDetail/EarningsNoteModal'
import { useEarningsNotes } from '@hooks/useEarningsNotes'

// Opens on the card's quarter; the picker lists the company's other quarters once they load.
const NotePopup = ({ company, onHide }) => {
  const { symbol } = company
  const [quarter, setQuarter] = useState(company.quarter)
  const { data } = useEarningsNotes(symbol)
  const quarters = data?.quarters?.length ? data.quarters : [{ quarter: company.quarter }]

  return (
    <EarningsNoteModal
      symbol={symbol}
      quarters={quarters}
      quarter={quarter}
      onSelect={setQuarter}
      onHide={onHide}
      stockHref={`/stock-data/${encodeURIComponent(symbol)}`}
    />
  )
}

export default NotePopup
