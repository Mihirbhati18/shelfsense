import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, shopStore, type StockRow } from '../api/client'
import { Button } from '../components/Button'
import { EmptyState, ScreenHeader } from '../components/Surfaces'
import { keepUnits } from '../format'
import { SOON_DAYS, stockNote, whole } from '../stock'
import styles from './Stock.module.css'

type Load = { state: 'loading' } | { state: 'error' } | { state: 'ready'; rows: StockRow[] }

function byUrgency(a: StockRow, b: StockRow) {
  const left = (r: StockRow) => r.days_left ?? Number.POSITIVE_INFINITY
  return left(a) - left(b) || a.product.display_name.localeCompare(b.product.display_name)
}

export function Stock() {
  const shopId = shopStore.get()
  const [load, setLoad] = useState<Load>({ state: 'loading' })
  const [query, setQuery] = useState('')

  const fetchStock = useMemo(
    () => () => {
      if (shopId === null) return
      api
        .getStock(shopId)
        .then((rows) => setLoad({ state: 'ready', rows }))
        .catch(() => setLoad({ state: 'error' }))
    },
    [shopId],
  )
  useEffect(fetchStock, [fetchStock])

  const rows = useMemo(() => {
    if (load.state !== 'ready') return []
    const words = query.toLowerCase().split(/\s+/).filter(Boolean)
    return load.rows
      .filter((r) => words.every((w) => r.product.display_name.toLowerCase().includes(w)))
      .sort(byUrgency)
  }, [load, query])

  if (shopId === null) {
    return (
      <EmptyState
        title="Set up your shop first"
        body="Your stock list fills in as you photograph shelves."
        action={<Link to="/shop">Set up shop</Link>}
      />
    )
  }
  if (load.state === 'loading') {
    return (
      <>
        <ScreenHeader title="Stock" hindi="स्टॉक" />
        <p className={styles.status} role="status">
          Loading your stock
        </p>
      </>
    )
  }
  if (load.state === 'error') {
    return (
      <>
        <ScreenHeader title="Stock" hindi="स्टॉक" />
        <div className={styles.status} role="alert">
          <p>The stock list could not be loaded.</p>
          <Button
            tone="plain"
            onClick={() => {
              setLoad({ state: 'loading' })
              fetchStock()
            }}
          >
            Try again
          </Button>
        </div>
      </>
    )
  }
  if (load.rows.length === 0) {
    return (
      <>
        <ScreenHeader title="Stock" hindi="स्टॉक" />
        <EmptyState
          title="Nothing counted yet"
          body="Photograph a shelf and confirm the packets. Each product then shows here with how many are left."
          action={<Link to="/scan">Photograph a shelf</Link>}
        />
      </>
    )
  }

  const soon = load.rows.filter((r) => r.days_left !== null && r.days_left <= SOON_DAYS).length
  return (
    <>
      <ScreenHeader
        title={`${load.rows.length} products`}
        hindi={soon ? `${soon} जल्दी ख़त्म होंगे` : 'स्टॉक'}
        context={soon ? `${soon} running out soon` : 'Stock'}
      />
      <div className={styles.search}>
        <label htmlFor="stock-search" className={styles.searchLabel}>
          Find a product
        </label>
        <input
          id="stock-search"
          type="search"
          className={styles.input}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Maggi, salt, Dettol"
          autoComplete="off"
        />
      </div>
      <p className={styles.explain}>
        Counts are estimates from your last shelf photo and the sales since. The small range is
        where the real number most likely is.
      </p>
      {rows.length === 0 ? (
        <p className={styles.status}>Nothing matches "{query}".</p>
      ) : (
        <ul className={styles.list}>
          {rows.map((row) => {
            const note = stockNote(row)
            const out = row.expected !== null && row.expected < 1
            return (
              <li key={row.product.id} className={styles.row}>
                <span className={styles.name}>
                  <strong>{keepUnits(row.product.display_name)}</strong>
                  <span className={styles[note.tone]}>{note.text}</span>
                </span>
                <span className={styles.amount}>
                  {row.expected === null ? (
                    <span className={styles.unknown}>?</span>
                  ) : out ? (
                    <span className={styles.outWord}>May be out</span>
                  ) : (
                    <>
                      <span className={styles.number}>
                        <span className="visually-hidden">about </span>
                        {whole(row.expected)}
                      </span>
                      {row.low !== null && row.high !== null && whole(row.high) > whole(row.low) && (
                        <span className={styles.range}>
                          {whole(row.low)} to {whole(row.high)}
                        </span>
                      )}
                    </>
                  )}
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </>
  )
}
