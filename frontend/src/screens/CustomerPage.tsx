import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, ApiError, whatsappLink, type PublicPage } from '../api/client'
import { ScreenHeader } from '../components/Surfaces'
import { keepUnits } from '../format'
import { LABEL_ORDER, LABELS } from '../labels'
import styles from './CustomerPage.module.css'

type Load = { state: 'loading' } | { state: 'closed' } | { state: 'error' } | { state: 'ready'; page: PublicPage }

function checked(days: number): string {
  if (days === 0) return 'Stock last checked today'
  return days === 1 ? 'Stock last checked yesterday' : `Stock last checked ${days} days ago`
}

/** What a customer sees after opening the shop's link or scanning its QR code. */
export function CustomerPage() {
  const { code = '' } = useParams()
  const [load, setLoad] = useState<Load>({ state: 'loading' })
  const [query, setQuery] = useState('')

  useEffect(() => {
    api
      .getPublicPage(code)
      .then((page) => {
        document.title = page.shop
        setLoad({ state: 'ready', page })
      })
      .catch((e: unknown) =>
        setLoad({ state: e instanceof ApiError && e.status === 404 ? 'closed' : 'error' }),
      )
    return () => {
      document.title = 'ShelfSense'
    }
  }, [code])

  if (load.state === 'loading') {
    return (
      <p className={styles.message} role="status">
        Opening the shop's page
      </p>
    )
  }
  if (load.state !== 'ready') {
    return (
      <div className={styles.message} role="alert">
        <h1 className={styles.heading}>
          {load.state === 'closed' ? 'This page is not open' : 'The page could not be loaded'}
        </h1>
        <p>
          {load.state === 'closed'
            ? 'The shop may have closed it or changed its link. Ask the shop for the new one.'
            : 'Check your connection, then open the link again.'}
        </p>
      </div>
    )
  }

  const { page } = load
  const wanted = query.trim().toLowerCase()
  const items = page.items.filter((i) => i.name.toLowerCase().includes(wanted))
  const ask = (text: string) => whatsappLink(text, page.whatsapp ?? '')

  return (
    <main className={styles.page}>
      <ScreenHeader
        title={page.shop}
        hindi="आज दुकान में क्या है"
        context={page.checked_days_ago === null ? undefined : checked(page.checked_days_ago)}
      />
      {page.items.length === 0 ? (
        <p className={styles.message}>The shop has not added its products yet.</p>
      ) : (
        <>
          <div className={styles.search}>
            <label htmlFor="customer-search">What are you looking for?</label>
            <input
              id="customer-search"
              type="search"
              className={styles.input}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              autoComplete="off"
            />
          </div>
          {LABEL_ORDER.map((label) => {
            const group = items.filter((i) => i.label === label)
            if (group.length === 0) return null
            const { text, hindi } = LABELS[label]
            return (
              <section key={label} aria-label={text}>
                <h2 className={`${styles.band} ${styles[label]}`}>
                  {text} <span lang="hi">{hindi}</span>
                </h2>
                <ul className={styles.list}>
                  {group.map((item) => (
                    <li key={item.name} className={styles.item}>
                      <span>{keepUnits(item.name)}</span>
                      {page.whatsapp && (
                        <a
                          href={ask(`Hello ${page.shop}, do you have ${item.name}?`)}
                          target="_blank"
                          rel="noreferrer"
                          aria-label={`Ask about ${item.name} on WhatsApp`}
                        >
                          Ask
                        </a>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}
          {items.length === 0 && (
            <p className={styles.message}>
              “{query.trim()}” is not on this page. The shop may still have it.{' '}
              {page.whatsapp && (
                <a
                  href={ask(`Hello ${page.shop}, do you have ${query.trim()}?`)}
                  target="_blank"
                  rel="noreferrer"
                >
                  Ask on WhatsApp
                </a>
              )}
            </p>
          )}
        </>
      )}
      <p className={styles.note}>
        The shop estimates its stock from shelf photos, so an item can sell out before you arrive.
      </p>
    </main>
  )
}
