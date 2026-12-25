import { useRef, useState, type ChangeEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError, shopStore, type ShopImport } from '../api/client'
import { Button } from '../components/Button'
import { Icon } from '../components/Icon'
import { ScreenHeader } from '../components/Surfaces'
import { keepUnits } from '../format'
import styles from './ImportList.module.css'

const products = (n: number) => (n === 1 ? '1 product' : `${n} products`)

/** Bring in a CSV from billing software: look at what was understood, then save. */
export function ImportList() {
  const shopId = shopStore.get()
  const fileRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<ShopImport | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function send(chosen: File, save: boolean) {
    if (shopId === null) return
    setBusy(true)
    setError(null)
    try {
      setResult(await api.importList(shopId, chosen, save))
    } catch (e) {
      const reason = e instanceof ApiError && e.status === 400 ? e.message : null
      setError(
        reason
          ? `This file cannot be used: ${reason}.`
          : e instanceof ApiError && e.status === 413
            ? 'This file is too large. Split it into smaller files.'
            : 'The file could not be sent. Check the connection and try again.',
      )
    } finally {
      setBusy(false)
    }
  }

  function choose(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0]
    event.target.value = ''
    if (!chosen) return
    setFile(chosen)
    setResult(null)
    void send(chosen, false)
  }

  const total = result ? result.new_products + result.known_products : 0
  return (
    <>
      <ScreenHeader context="Your shop" title="List from billing software" hindi="बिलिंग सॉफ़्टवेयर से सूची">
        <Link to="/shop" className={styles.back} aria-label="Back to your shop">
          <Icon name="cross" />
        </Link>
      </ScreenHeader>
      <div className={styles.body}>
        {!result && (
          <p>
            In your software, export the stock or item list as CSV. It needs a column with product
            names. Company, packing, MRP, barcode and stock are used when they are there.
          </p>
        )}
        <input
          ref={fileRef}
          className="visually-hidden"
          type="file"
          accept=".csv,text/csv,text/plain"
          tabIndex={-1}
          aria-label="CSV file"
          onChange={choose}
        />
        {!result?.saved && (
          <Button
            wide
            tone={result ? 'plain' : 'sign'}
            disabled={busy}
            onClick={() => fileRef.current?.click()}
          >
            {result ? 'Choose another file' : 'Choose CSV file'}
          </Button>
        )}
        {busy && <p role="status">Reading the file</p>}
        {error && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}

        {result && !result.saved && (
          <section className={styles.preview} aria-label="What was found">
            <h2 className={styles.heading}>{products(total)} found</h2>
            <p>
              {result.new_products} new, {result.known_products} already in the list
              {result.with_stock > 0 && `, ${result.with_stock} with a stock number`}.
            </p>
            {result.examples.length > 0 && (
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th scope="col">First products</th>
                    <th scope="col">Stock</th>
                  </tr>
                </thead>
                <tbody>
                  {result.examples.map((row) => (
                    <tr key={row.name}>
                      <td>{keepUnits(row.name)}</td>
                      <td>{row.stock ?? 'none'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {result.problem_count > 0 && (
              <div className={styles.problems}>
                <strong>
                  {result.problem_count === 1
                    ? '1 row will be left out'
                    : `${result.problem_count} rows will be left out`}
                </strong>
                <ul>
                  {result.problems.map((p) => (
                    <li key={p.row}>
                      Row {p.row}: {p.message}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {total > 0 && (
              <>
                <p>Do the names and stock look right? Nothing is saved yet.</p>
                <Button wide disabled={busy} onClick={() => file && void send(file, true)}>
                  Save {products(total)}
                </Button>
              </>
            )}
          </section>
        )}
        {result?.saved && (
          <p className={styles.saved} role="status">
            <Icon name="check" strokeWidth={3} />
            <span>
              {products(total)} saved. <Link to="/stock">See your stock</Link>
            </span>
          </p>
        )}
      </div>
    </>
  )
}
