import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, shopStore, type Distributor, type Product, type Supplied } from '../api/client'
import { Button } from '../components/Button'
import { Icon } from '../components/Icon'
import { Stepper } from '../components/Stepper'
import { ScreenHeader } from '../components/Surfaces'
import { keepUnits } from '../format'
import styles from './Distributors.module.css'

const SEARCH_AFTER_MS = 300
const FAILED = 'That did not save. Check the connection and try again.'
const days = (n: number) => (n === 0 ? 'the same day' : n === 1 ? '1 day' : `${n} days`)

function Back({ to, label }: { to: string; label: string }) {
  return (
    <Link to={to} className={styles.back} aria-label={label}>
      <Icon name="cross" />
    </Link>
  )
}

export function Distributors() {
  const shopId = shopStore.get()
  const navigate = useNavigate()
  const [list, setList] = useState<Distributor[] | null>(null)
  const [name, setName] = useState('')
  const [lead, setLead] = useState(2)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (shopId === null) return
    api
      .getDistributors(shopId)
      .then(setList)
      .catch(() => setError('Your distributors could not be loaded. Check the connection.'))
  }, [shopId])

  async function add(event: FormEvent) {
    event.preventDefault()
    if (shopId === null) return
    if (!name.trim()) {
      setError('Type the distributor’s name.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const added = await api.addDistributor(shopId, name.trim(), lead)
      navigate(`/shop/distributors/${added.id}`)
    } catch {
      setError(FAILED)
      setSaving(false)
    }
  }

  return (
    <>
      <ScreenHeader context="Your shop" title="Distributors" hindi="माल देने वाले">
        <Back to="/shop" label="Back to your shop" />
      </ScreenHeader>
      {list && list.length > 0 && (
        <ul className={styles.list}>
          {list.map((d) => (
            <li key={d.id}>
              <Link className={styles.row} to={`/shop/distributors/${d.id}`}>
                <span>
                  <strong className={styles.name}>{d.name}</strong>
                  <span className={styles.small}>
                    Delivers in {days(d.lead_days)}, {d.products.length}{' '}
                    {d.products.length === 1 ? 'product' : 'products'}
                  </span>
                </span>
                <Icon name="forward" />
              </Link>
            </li>
          ))}
        </ul>
      )}
      <form className={styles.form} onSubmit={add} noValidate>
        <h2 className={styles.heading}>Add a distributor</h2>
        <label className={styles.label} htmlFor="distributor-name">
          Name
        </label>
        <input
          id="distributor-name"
          className={styles.input}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Sharma Traders"
          autoComplete="off"
        />
        <LeadDays value={lead} onChange={setLead} />
        {error && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}
        <Button type="submit" wide disabled={saving}>
          {saving ? 'Saving' : 'Add and choose products'}
        </Button>
      </form>
    </>
  )
}

function LeadDays({ value, onChange }: { value: number; onChange: (days: number) => void }) {
  return (
    <div className={styles.lead}>
      <span>
        <strong className={styles.label}>Days to deliver</strong>
        <span className={styles.small}>From your order to the stock arriving</span>
      </span>
      <Stepper value={value} unit="day" onChange={onChange} />
    </div>
  )
}

/** One distributor: name, days, and what they supply in which pack. */
export function DistributorEdit() {
  const shopId = shopStore.get()
  const id = Number(useParams().id)
  const navigate = useNavigate()
  const [loaded, setLoaded] = useState(false)
  const [name, setName] = useState('')
  const [lead, setLead] = useState(2)
  const [supplied, setSupplied] = useState<Supplied[]>([])
  const [counted, setCounted] = useState<Product[]>([]) // in the shop, with nobody supplying them
  const [query, setQuery] = useState('')
  const [found, setFound] = useState<{ query: string; products: Product[] } | null>(null)
  const [removing, setRemoving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (shopId === null) return
    Promise.all([api.getDistributors(shopId), api.getStock(shopId)])
      .then(([all, stock]) => {
        const mine = all.find((d) => d.id === id)
        if (!mine) throw new Error('gone')
        const served = new Set(all.flatMap((d) => d.products.map((s) => s.product.id)))
        setName(mine.name)
        setLead(mine.lead_days)
        setSupplied(mine.products)
        setCounted(stock.map((r) => r.product).filter((p) => !served.has(p.id)))
        setLoaded(true)
      })
      .catch(() => setError('This distributor could not be loaded.'))
  }, [id, shopId])

  const text = query.trim()
  useEffect(() => {
    if (text.length < 2) return
    let current = true
    const timer = window.setTimeout(() => {
      api
        .searchProducts(text, 8)
        .then((matches) => {
          if (current) setFound({ query: text, products: matches.map((m) => m.product) })
        })
        .catch(() => {
          if (current) setError('The list could not be searched. Check the connection.')
        })
    }, SEARCH_AFTER_MS)
    return () => {
      current = false
      window.clearTimeout(timer)
    }
  }, [text])

  async function run(task: () => Promise<unknown>) {
    setSaving(true)
    setError(null)
    try {
      await task()
      navigate('/shop/distributors')
    } catch {
      setError(FAILED)
      setSaving(false)
    }
  }

  function save() {
    if (!name.trim()) {
      setError('Type the distributor’s name.')
      return
    }
    void run(async () => {
      await api.changeDistributor(shopId!, id, name.trim(), lead)
      await api.setSupplied(shopId!, id, supplied)
    })
  }

  const header = (
    <ScreenHeader context="Distributor" title={name || 'Distributor'}>
      <Back to="/shop/distributors" label="Back to distributors" />
    </ScreenHeader>
  )
  if (!loaded) {
    return (
      <>
        {header}
        <p className={styles.form} role={error ? 'alert' : 'status'}>
          {error ?? 'Loading'}
        </p>
      </>
    )
  }

  const has = new Set(supplied.map((s) => s.product.id))
  const searched = found !== null && found.query === text && text.length >= 2
  const offers = (searched ? found.products : text ? [] : counted).filter((p) => !has.has(p.id))
  const setPack = (productId: number, size: number) =>
    setSupplied((all) =>
      all.map((s) => (s.product.id === productId ? { ...s, pack_size: size } : s)),
    )

  return (
    <>
      {header}
      <div className={styles.form}>
        <label className={styles.label} htmlFor="edit-name">
          Name
        </label>
        <input
          id="edit-name"
          className={styles.input}
          value={name}
          onChange={(e) => setName(e.target.value)}
          autoComplete="off"
        />
        <LeadDays value={lead} onChange={setLead} />

        <h2 className={styles.heading}>What they bring</h2>
        {supplied.length === 0 && <p>Nothing chosen yet. Pick products below.</p>}
        <ul className={styles.supplied}>
          {supplied.map(({ product, pack_size: size }) => (
            <li key={product.id} className={styles.item}>
              <strong className={styles.name}>{keepUnits(product.display_name)}</strong>
              <label className={styles.pack}>
                Pieces in one pack
                <input
                  className={styles.number}
                  type="number"
                  inputMode="numeric"
                  min={1}
                  value={size}
                  onChange={(e) => setPack(product.id, Math.max(1, Math.floor(Number(e.target.value)) || 1))}
                />
              </label>
              <button
                type="button"
                className={styles.remove}
                aria-label={`Remove ${product.display_name}`}
                onClick={() => setSupplied((all) => all.filter((s) => s.product.id !== product.id))}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>

        <label className={styles.label} htmlFor="product-search">
          Find a product to add
        </label>
        <input
          id="product-search"
          type="search"
          className={styles.input}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Maggi, salt, Dettol"
          autoComplete="off"
        />
        {offers.length > 0 && (
          <section className={styles.offers} aria-label="Products to add">
            {!text && <p>On your shelves, with no distributor yet:</p>}
            {offers.map((product) => (
              <button
                key={product.id}
                type="button"
                className={styles.offer}
                onClick={() => setSupplied((all) => [...all, { product, pack_size: 1 }])}
              >
                <span aria-hidden="true" className={styles.plus}>
                  +
                </span>
                {keepUnits(product.display_name)}
              </button>
            ))}
          </section>
        )}
        {searched && offers.length === 0 && <p>Nothing else in the list matches “{text}”.</p>}

        {error && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}
        <Button wide disabled={saving} onClick={save}>
          {saving ? 'Saving' : 'Save distributor'}
        </Button>
        {removing ? (
          <div className={styles.confirm}>
            <p>Remove {name}? The products stay in your shop, with no distributor.</p>
            <div className={styles.buttons}>
              <Button
                tone="stop"
                disabled={saving}
                onClick={() => void run(() => api.removeDistributor(shopId!, id))}
              >
                Yes, remove
              </Button>
              <Button tone="plain" onClick={() => setRemoving(false)}>
                Keep
              </Button>
            </div>
          </div>
        ) : (
          <button type="button" className={styles.remove} onClick={() => setRemoving(true)}>
            Remove this distributor
          </button>
        )}
      </div>
    </>
  )
}
