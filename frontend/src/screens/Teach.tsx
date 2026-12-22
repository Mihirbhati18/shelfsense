import { useEffect, useId, useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { api, ApiError, type Product, type Scan, type ScanItem } from '../api/client'
import { Button } from '../components/Button'
import { Crop } from '../components/Crop'
import { Icon } from '../components/Icon'
import { ScreenHeader } from '../components/Surfaces'
import { keepUnits } from '../format'
import styles from './Teach.module.css'

const SEARCH_AFTER_MS = 300
const SHOWN = 6

const isBarcode = (text: string) => /^\d{8}$|^\d{12,14}$/.test(text.replace(/[\s-]/g, ''))
const status = (error: unknown) => (error instanceof ApiError ? error.status : 0)

interface TeachProps {
  photo: string
  scan: Scan
  item: ScanItem
  /** Saves the answer. The barcode is given only when it is this product's own. */
  onAnswer: (product: Product, barcode?: string) => Promise<void>
  onClose: () => void
}

/** Say what one packet is: by its barcode, by name, or as a product new to the list. */
export function Teach({ photo, scan, item, onAnswer, onClose }: TeachProps) {
  const fileRef = useRef<HTMLInputElement>(null)
  const [query, setQuery] = useState('')
  const [found, setFound] = useState<{ query: string; products: Product[] } | null>(null)
  // A barcode that was read but is not in the list yet: it goes on the new product.
  const [newCode, setNewCode] = useState<string | null>(null)
  // A barcode match waits for a Yes: the wrong packet's bars would teach a wrong, trusted lesson.
  const [matched, setMatched] = useState<{ product: Product; code: string } | null>(null)
  const [adding, setAdding] = useState(false)
  const [busy, setBusy] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const text = query.trim()

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [adding])

  // Search as they type, by name.
  useEffect(() => {
    if (text.length < 2 || /^[\d\s-]+$/.test(text)) return
    let current = true
    const timer = window.setTimeout(() => {
      api
        .searchProducts(text, SHOWN)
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

  async function run(label: string, task: () => Promise<void>) {
    setBusy(label)
    setError(null)
    setNotice(null)
    setMatched(null)
    try {
      await task()
    } catch {
      setError('That did not save. Check the connection and try again.')
    } finally {
      setBusy(null)
    }
  }

  async function lookUp(code: string) {
    let product: Product
    try {
      product = await api.productByBarcode(code)
    } catch (e) {
      if (status(e) === 400) {
        setError('That number is not a full barcode. Check the digits under the bars.')
        return
      }
      if (status(e) !== 404) throw e
      setNewCode(code)
      setQuery('')
      setNotice(`Barcode ${code} is not in the list yet. Search by name, or add a new product.`)
      return
    }
    setMatched({ product, code })
  }

  function photographBarcode(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = '' // the same photo can be tried again
    if (!file) return
    void run('Reading the barcode', async () => {
      let code: string
      try {
        code = (await api.readBarcode(file)).barcode
      } catch (e) {
        if (status(e) !== 404 && status(e) !== 400) throw e
        setError('No barcode could be read. Go closer, keep still, or type the number.')
        return
      }
      await lookUp(code)
    })
  }

  function submitSearch(event: FormEvent) {
    event.preventDefault()
    const code = text.replace(/[\s-]/g, '')
    if (isBarcode(code)) void run('Looking up the barcode', () => lookUp(code))
  }

  const digits = /^[\d\s-]+$/.test(text) && text.length > 0
  const searched = found !== null && found.query === text && !digits
  const choices = text ? (searched ? found.products : []) : item.options.slice(0, SHOWN)

  if (adding) {
    return (
      <NewProduct
        photo={photo}
        scan={scan}
        item={item}
        name={digits ? '' : text}
        code={newCode}
        onBack={() => setAdding(false)}
        onExists={(name) => {
          setAdding(false)
          setQuery(name)
          setNotice('A product with that name or barcode is already in the list. Pick it below.')
        }}
        onAnswer={onAnswer}
      />
    )
  }

  return (
    <div className={styles.page}>
      <ScreenHeader context="Add this product" title="What is this packet?" hindi="यह कौन सा पैकेट है?">
        <CloseButton label="Back to the shelf" onClick={onClose} />
      </ScreenHeader>

      <div className={styles.body}>
        <div className={styles.barcode}>
          <div className={styles.top}>
            <Crop photo={photo} scan={scan} item={item} />
            <p>The barcode is the surest way. The app then trusts this photo straight away.</p>
          </div>
          <Button icon="camera" wide disabled={busy !== null} onClick={() => fileRef.current?.click()}>
            Photograph the barcode
          </Button>
          <input
            ref={fileRef}
            className="visually-hidden"
            type="file"
            accept="image/*"
            capture="environment"
            tabIndex={-1}
            aria-label="Photo of the barcode"
            onChange={photographBarcode}
          />
        </div>

        <form className={styles.search} onSubmit={submitSearch}>
          <label className={styles.label} htmlFor="teach-search">
            Or type its name or barcode number
          </label>
          <input
            id="teach-search"
            className={styles.input}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value)
              setError(null)
              setMatched(null)
            }}
            placeholder="Maggi 70 g"
            autoComplete="off"
            enterKeyHint="search"
          />
          {digits && (
            <Button type="submit" tone="plain" disabled={busy !== null || !isBarcode(text)}>
              Find this barcode
            </Button>
          )}
        </form>

        {busy && (
          <p className={styles.notice} role="status">
            {busy}
          </p>
        )}
        {notice && (
          <p className={styles.notice} role="status">
            {notice}
          </p>
        )}
        {error && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}

        {matched && (
          <section className={styles.matched} aria-label="Barcode match">
            <p>This barcode is for</p>
            <h2 className={styles.matchedName}>{keepUnits(matched.product.display_name)}</h2>
            <p>Is that the packet in the photo above?</p>
            <div className={styles.yesNo}>
              <Button
                tone="plain"
                onClick={() => void run('Saving', () => onAnswer(matched.product, matched.code))}
              >
                Yes, save it
              </Button>
              <Button tone="plain" onClick={() => setMatched(null)}>
                No
              </Button>
            </div>
          </section>
        )}

        {!matched && choices.length > 0 && (
          <section className={styles.results} aria-label={text ? 'Matching products' : 'Closest products'}>
            <h2 className={styles.label}>{text ? 'Tap the right one' : 'Could it be one of these?'}</h2>
            {choices.map((product) => (
              <button
                key={product.id}
                type="button"
                className={styles.choice}
                disabled={busy !== null}
                onClick={() => void run('Saving', () => onAnswer(product))}
              >
                {keepUnits(product.display_name)}
              </button>
            ))}
          </section>
        )}
        {searched && choices.length === 0 && <p>Nothing in the list matches "{text}".</p>}

        <div className={styles.newProduct}>
          <p>Not in the list?</p>
          <Button tone="plain" wide disabled={busy !== null} onClick={() => setAdding(true)}>
            Add a new product
          </Button>
        </div>
      </div>
    </div>
  )
}

function CloseButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" className={styles.close} aria-label={label} onClick={onClick}>
      <Icon name="cross" />
    </button>
  )
}

interface NewProductProps extends Pick<TeachProps, 'photo' | 'scan' | 'item' | 'onAnswer'> {
  name: string
  code: string | null
  onBack: () => void
  onExists: (name: string) => void
}

function NewProduct({ photo, scan, item, name, code, onBack, onExists, onAnswer }: NewProductProps) {
  const [values, setValues] = useState({ brand: '', product: name, size: '', barcode: code ?? '' })
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  // Kept so that a second try after a lost connection does not add it twice.
  const created = useRef<Product | null>(null)

  const field = (key: keyof typeof values) => ({
    value: values[key],
    onChange: (e: ChangeEvent<HTMLInputElement>) => {
      created.current = null
      setValues((v) => ({ ...v, [key]: e.target.value }))
    },
  })

  async function submit(event: FormEvent) {
    event.preventDefault()
    const brand = values.brand.trim()
    const product = values.product.trim()
    const barcode = values.barcode.replace(/[\s-]/g, '')
    if (!brand || !product) {
      setError('Fill in the brand and the name.')
      return
    }
    if (barcode && !isBarcode(barcode)) {
      setError('A barcode has 8, 12, 13 or 14 digits. Leave it empty if you are not sure.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      created.current ??= await api.createProduct({
        brand,
        product,
        size: values.size.trim() || null,
        barcode: barcode || null,
      })
      await onAnswer(created.current, barcode || undefined)
    } catch (e) {
      if (status(e) === 409 && !created.current) onExists(`${brand} ${product}`)
      else if (status(e) === 422) setError('That barcode has a wrong digit. Check it, or leave it empty.')
      else setError('That did not save. Check the connection and try again.')
      setSaving(false)
    }
  }

  return (
    <div className={styles.page}>
      <ScreenHeader context="Add this product" title="New product" hindi="नया सामान">
        <CloseButton label="Back to search" onClick={onBack} />
      </ScreenHeader>
      <form className={styles.body} onSubmit={submit} noValidate>
        <div className={styles.top}>
          <Crop photo={photo} scan={scan} item={item} />
          <p>Copy the words from the packet. This photo teaches the app what it looks like.</p>
        </div>
        <Field label="Brand" placeholder="Maggi" {...field('brand')} />
        <Field label="Name" placeholder="Masala Noodles" {...field('product')} />
        <Field label="Size" hint="if printed" placeholder="70 g" {...field('size')} />
        <Field label="Barcode" hint="if you have it" inputMode="numeric" {...field('barcode')} />
        {error && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}
        <Button type="submit" wide disabled={saving}>
          {saving ? 'Saving' : 'Save product'}
        </Button>
      </form>
    </div>
  )
}

interface FieldProps {
  label: string
  hint?: string
  value: string
  placeholder?: string
  inputMode?: 'numeric'
  onChange: (event: ChangeEvent<HTMLInputElement>) => void
}

function Field({ label, hint, ...input }: FieldProps) {
  const id = useId()
  return (
    <div className={styles.field}>
      <label className={styles.label} htmlFor={id}>
        {label} {hint && <span className={styles.hint}>{hint}</span>}
      </label>
      <input id={id} className={styles.input} autoComplete="off" {...input} />
    </div>
  )
}
