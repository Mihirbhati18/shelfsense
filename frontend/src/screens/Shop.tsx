import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api, shopStore, type Setup } from '../api/client'
import { Button } from '../components/Button'
import { Icon } from '../components/Icon'
import { ScreenHeader } from '../components/Surfaces'
import styles from './Shop.module.css'

export function Shop() {
  const [shopId, setShopId] = useState(shopStore.get())
  if (shopId === null) return <NewShop onSaved={setShopId} />
  return <ShopSetup key={shopId} shopId={shopId} onNewShop={setShopId} />
}

function NewShop({ onSaved }: { onSaved: (id: number) => void }) {
  return (
    <>
      <ScreenHeader title="Set up your shop" hindi="आपकी दुकान" />
      <NameForm button="Save shop" onSaved={onSaved} />
    </>
  )
}

function NameForm({ button, onSaved }: { button: string; onSaved: (id: number) => void }) {
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!name.trim()) {
      setError('Type your shop name to continue.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const shop = await api.createShop(name.trim())
      shopStore.set(shop.id)
      onSaved(shop.id)
    } catch {
      setError('The shop could not be saved. Check the connection and try again.')
      setSaving(false)
    }
  }

  return (
    <form className={styles.form} onSubmit={submit} noValidate>
      <label className={styles.label} htmlFor="shop-name">
        Shop name
      </label>
      <input
        id="shop-name"
        className={styles.input}
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder="Ramesh Kirana"
        autoComplete="organization"
        aria-invalid={error !== null}
        aria-describedby={error ? 'shop-error' : undefined}
      />
      {error && (
        <p id="shop-error" className={styles.error} role="alert">
          {error}
        </p>
      )}
      <Button type="submit" wide disabled={saving}>
        {saving ? 'Saving' : button}
      </Button>
    </form>
  )
}

/** What the shop has set up, what is still missing, and one action for each. */
function ShopSetup({ shopId, onNewShop }: { shopId: number; onNewShop: (id: number) => void }) {
  const [name, setName] = useState<string | null>(null)
  const [setup, setSetup] = useState<Setup | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(() => {
    Promise.all([api.getShop(shopId), api.getSetup(shopId)])
      .then(([shop, state]) => {
        setName(shop.name)
        setSetup(state)
        setError(null)
      })
      .catch(() => setError('Your shop could not be loaded. Check the connection and try again.'))
  }, [shopId])
  useEffect(refresh, [refresh])

  async function loadStarter() {
    setLoading(true)
    setError(null)
    try {
      await api.loadStarter()
      refresh()
    } catch {
      setError('The products could not be loaded. Check the connection and try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <ScreenHeader context="Your shop" title={name ?? 'Your shop'} hindi="दुकान की तैयारी" />
      {error && (
        <div className={styles.problem} role="alert">
          <p className={styles.error}>{error}</p>
          {!setup && (
            <Button tone="plain" onClick={refresh}>
              Try again
            </Button>
          )}
        </div>
      )}
      {!setup && !error && (
        <p className={styles.status} role="status">
          Loading your shop
        </p>
      )}
      {setup && (
        <ul className={styles.steps}>
          <Step
            title="Common products"
            done={setup.starter_loaded}
            text={
              setup.starter_loaded
                ? `${setup.products} products in the list. Names are suggested as you scan.`
                : `Load ${setup.starter} products sold across India, so names are suggested from the first photo.`
            }
          >
            {!setup.starter_loaded && (
              <Button wide disabled={loading} onClick={loadStarter}>
                {loading ? 'Loading' : 'Load products'}
              </Button>
            )}
          </Step>
          <Step
            title="Distributors"
            done={setup.distributors > 0 && setup.without_distributor === 0}
            text={distributorText(setup)}
          >
            <Link className={styles.action} to="/shop/distributors">
              {setup.distributors > 0 ? 'See distributors' : 'Add a distributor'}
            </Link>
          </Step>
          <Step
            title="Page for customers"
            text="A link and QR code that show what you have, so customers check before they come."
          >
            <Link className={styles.action} to="/shop/page">
              Open page settings
            </Link>
          </Step>
          <Step
            title="List from billing software"
            text="Already use a billing program? Bring in your products and stock from a CSV file."
          >
            <Link className={styles.action} to="/shop/import">
              Choose a file
            </Link>
          </Step>
        </ul>
      )}
      <details className={styles.more}>
        <summary>Start another shop on this phone</summary>
        <NameForm button="Start a new shop" onSaved={onNewShop} />
      </details>
      <p className={styles.credit}>
        Common products come from{' '}
        <a href="https://world.openfoodfacts.org" target="_blank" rel="noreferrer">
          Open Food Facts
        </a>{' '}
        contributors (ODbL).
      </p>
    </>
  )
}

function distributorText({ distributors, without_distributor: missing }: Setup): string {
  if (distributors === 0) return 'Who brings your stock, and in how many days? Orders are grouped by them.'
  const added = distributors === 1 ? '1 distributor added.' : `${distributors} distributors added.`
  if (missing === 0) return added
  return `${added} ${missing} counted ${missing === 1 ? 'product has' : 'products have'} none yet.`
}

interface StepProps {
  title: string
  text: string
  done?: boolean
  children?: ReactNode
}

function Step({ title, text, done = false, children }: StepProps) {
  return (
    <li className={styles.step}>
      <h2 className={styles.stepTitle}>
        {title}
        {done && (
          <span className={styles.done}>
            <Icon name="check" size={18} strokeWidth={3} /> Done
          </span>
        )}
      </h2>
      <p>{text}</p>
      {children}
    </li>
  )
}
