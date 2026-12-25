import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { renderSVG } from 'uqr'
import { api, ApiError, shopStore, whatsappLink, type ShopPage } from '../api/client'
import { Button } from '../components/Button'
import { Icon } from '../components/Icon'
import { ScreenHeader } from '../components/Surfaces'
import { keepUnits } from '../format'
import { LABELS } from '../labels'
import styles from './PageSettings.module.css'

const pageUrl = (code: string) => `${window.location.origin}/s/${code}`

/** The shopkeeper decides whether customers have a page, and what is on it. */
export function PageSettings() {
  const shopId = shopStore.get()
  const [page, setPage] = useState<ShopPage | null>(null)
  const [shopName, setShopName] = useState('')
  const [phone, setPhone] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [changingLink, setChangingLink] = useState(false)

  function show(next: ShopPage) {
    setPage(next)
    setPhone(next.whatsapp ?? '')
  }

  useEffect(() => {
    if (shopId === null) return
    Promise.all([api.getPage(shopId), api.getShop(shopId)])
      .then(([loaded, shop]) => {
        show(loaded)
        setShopName(shop.name)
      })
      .catch(() => setError('The page settings could not be loaded. Check the connection.'))
  }, [shopId])

  async function run(task: () => Promise<ShopPage>, done: string | null = null) {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      show(await task())
      setMessage(done)
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 422
          ? 'That is not a full mobile number. Type 10 digits, or leave it empty.'
          : 'That did not save. Check the connection and try again.',
      )
    } finally {
      setBusy(false)
    }
  }

  const hidden = page?.products.filter((p) => p.hidden).map((p) => p.product.id) ?? []
  const change = (
    next: Partial<{ open: boolean; whatsapp: string | null; hidden: number[] }>,
    done?: string,
  ) =>
    run(
      () =>
        api.changePage(shopId!, {
          open: page!.open,
          whatsapp: page!.whatsapp,
          hidden,
          ...next,
        }),
      done,
    )

  async function copy(url: string) {
    try {
      await navigator.clipboard.writeText(url)
      setMessage('Link copied.')
    } catch {
      setError('The link could not be copied. Press and hold it to copy.')
    }
  }

  const url = page?.open && page.code ? pageUrl(page.code) : null
  const shown = page?.products.filter((p) => !p.hidden).length ?? 0

  return (
    <>
      <div className={styles.screenOnly}>
        <ScreenHeader context="Your shop" title="Page for customers" hindi="ग्राहकों के लिए पेज">
          <Link to="/shop" className={styles.back} aria-label="Back to your shop">
            <Icon name="cross" />
          </Link>
        </ScreenHeader>
      </div>
      <div className={styles.body}>
        {!page && !error && <p role="status">Loading</p>}
        {page && !url && (
          <>
            <p>
              Customers open a link and see each product as {LABELS.available.text}, {LABELS.few.text}{' '}
              or {LABELS.ask.text}. They never see numbers, sales or your distributors.
            </p>
            <Button wide disabled={busy} onClick={() => void change({ open: true })}>
              Open the page
            </Button>
          </>
        )}
        {url && (
          <section className={styles.link} aria-label="Your link">
            <div className={styles.poster}>
              <strong className={styles.posterName}>{shopName}</strong>
              <span>Scan to see what is in the shop today</span>
              <span lang="hi">स्कैन करें और देखें आज क्या मिलेगा</span>
            </div>
            {/* Drawn here on the phone; the link is not sent to any other service. */}
            <div
              className={styles.qr}
              role="img"
              aria-label="QR code for your page"
              dangerouslySetInnerHTML={{ __html: renderSVG(url, { border: 2 }) }}
            />
            <a className={styles.url} href={url} target="_blank" rel="noreferrer">
              {url.replace(/^https?:\/\//, '')}
            </a>
            <div className={styles.buttons}>
              <a
                className={styles.share}
                href={whatsappLink(`See what we have in the shop today: ${url}`)}
                target="_blank"
                rel="noreferrer"
              >
                <Icon name="whatsapp" /> Share
              </a>
              <Button tone="plain" onClick={() => void copy(url)}>
                Copy link
              </Button>
              <Button tone="plain" onClick={() => window.print()}>
                Print QR code
              </Button>
              <Button tone="plain" disabled={busy} onClick={() => void change({ open: false })}>
                Close the page
              </Button>
            </div>
          </section>
        )}
        {message && (
          <p className={styles.done} role="status">
            {message}
          </p>
        )}
        {error && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}

        {page && (
          <form
            className={styles.phone}
            onSubmit={(e) => {
              e.preventDefault()
              void change({ whatsapp: phone }, phone.trim() ? 'Number saved.' : 'Number removed.')
            }}
            noValidate
          >
            <label className={styles.label} htmlFor="page-phone">
              WhatsApp number for customers
            </label>
            <p className={styles.small}>
              Optional. Anyone with the link can see it and ask you about a product.
            </p>
            <input
              id="page-phone"
              type="tel"
              inputMode="tel"
              className={styles.input}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="98765 43210"
              autoComplete="tel"
            />
            <Button type="submit" tone="plain" disabled={busy}>
              Save number
            </Button>
          </form>
        )}

        {page && page.products.length === 0 && (
          <p>
            Nothing is counted yet, so the page would be empty. <Link to="/scan">Photograph a shelf</Link>
          </p>
        )}
        {page && page.products.length > 0 && (
          <section aria-label="Products on the page">
            <h2 className={styles.heading}>
              {shown} of {page.products.length} on the page
            </h2>
            <p className={styles.small}>Untick anything customers should not see.</p>
            <ul className={styles.list}>
              {page.products.map(({ product, label, hidden: isHidden }) => (
                <li key={product.id}>
                  <label className={styles.product}>
                    <input
                      type="checkbox"
                      checked={!isHidden}
                      disabled={busy}
                      onChange={() =>
                        void change({
                          hidden: isHidden
                            ? hidden.filter((id) => id !== product.id)
                            : [...hidden, product.id],
                        })
                      }
                    />
                    <span className={styles.name}>{keepUnits(product.display_name)}</span>
                    <span className={styles.small}>{LABELS[label].text}</span>
                  </label>
                </li>
              ))}
            </ul>
          </section>
        )}

        {url &&
          (changingLink ? (
            <div className={styles.warning}>
              <p>The old link and every printed QR code will stop working. Make a new one?</p>
              <div className={styles.buttons}>
                <Button
                  tone="stop"
                  disabled={busy}
                  onClick={() => {
                    setChangingLink(false)
                    void run(() => api.newPageLink(shopId!), 'New link made.')
                  }}
                >
                  Yes, new link
                </Button>
                <Button tone="plain" onClick={() => setChangingLink(false)}>
                  Keep this one
                </Button>
              </div>
            </div>
          ) : (
            <button type="button" className={styles.textButton} onClick={() => setChangingLink(true)}>
              Make a new link
            </button>
          ))}
      </div>
    </>
  )
}
