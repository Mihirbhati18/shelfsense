import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError, shopStore, whatsappLink, type Reorder } from '../api/client'
import { Button } from '../components/Button'
import { Icon } from '../components/Icon'
import { EmptyState, Panel, ScreenHeader } from '../components/Surfaces'
import { keepUnits, packs, pieces } from '../format'
import styles from './Today.module.css'

type Load =
  | { state: 'loading' }
  | { state: 'error'; message: string }
  | { state: 'ready'; data: Reorder }

export function Today() {
  const shopId = shopStore.get()
  const [load, setLoad] = useState<Load>({ state: 'loading' })

  // Only sets state when the request settles, so it is safe to call from an effect.
  const fetchOrders = useCallback(() => {
    if (shopId === null) return
    api
      .getReorder(shopId)
      .then((data) => setLoad({ state: 'ready', data }))
      .catch((error: unknown) =>
        setLoad({
          state: 'error',
          message:
            error instanceof ApiError && error.status === 0
              ? 'The ShelfSense server is not answering. Check that it is running, then try again.'
              : 'The order list could not be loaded. Try again.',
        }),
      )
  }, [shopId])

  useEffect(fetchOrders, [fetchOrders])

  function retry() {
    setLoad({ state: 'loading' })
    fetchOrders()
  }

  if (shopId === null) {
    return (
      <EmptyState
        title="Set up your shop first"
        body="Give your shop a name. Then photograph a shelf and ShelfSense starts learning your products."
        action={
          <Link className={styles.linkButton} to="/shop">
            Set up shop
          </Link>
        }
      />
    )
  }

  if (load.state === 'loading') {
    return (
      <>
        <ScreenHeader title="Today" />
        <p className={styles.status} role="status">
          Loading today's order list
        </p>
      </>
    )
  }

  if (load.state === 'error') {
    return (
      <>
        <ScreenHeader title="Today" />
        <div className={styles.body} role="alert">
          <p>{load.message}</p>
          <Button tone="plain" onClick={retry}>
            Try again
          </Button>
        </div>
      </>
    )
  }

  const { orders, not_moving: notMoving } = load.data
  const toOrder = orders.flatMap((o) => o.lines).filter((l) => l.urgency === 'order')
  const toCheck = orders.flatMap((o) => o.lines).filter((l) => l.urgency === 'check')

  if (orders.length === 0) {
    return (
      <>
        <ScreenHeader title="Nothing to order today" hindi="आज कुछ नहीं मँगाना" />
        <EmptyState
          title="Your shelves look stocked"
          body="When something is about to run out before a delivery could arrive, it shows up here."
          action={
            <Link className={styles.linkButton} to="/scan">
              Photograph a shelf
            </Link>
          }
        />
      </>
    )
  }

  const count = toOrder.length
  return (
    <>
      <ScreenHeader
        title={count === 1 ? '1 thing to order today' : `${count} things to order today`}
        hindi={`आज ${count} चीज़ें मँगानी हैं`}
      />
      <div className={styles.body}>
        {orders.map((order) => {
          const lines = order.lines.filter((l) => l.urgency === 'order')
          if (lines.length === 0) return null
          return (
            <Panel key={order.distributor} label={`Order for ${order.distributor}`}>
              <h2 className={styles.distributor}>{order.distributor}</h2>
              <ul className={styles.lines}>
                {lines.map((line) => (
                  <li key={line.product.id} className={styles.line}>
                    <span>{keepUnits(line.product.display_name)}</span>
                    <span className={styles.qty}>
                      <strong>{packs(line.packs, line.product.pack_type)}</strong>
                      <span className={styles.pieces}>{pieces(line.packs, line.units)}</span>
                    </span>
                  </li>
                ))}
              </ul>
              <div className={styles.send}>
                <a
                  className={styles.whatsapp}
                  href={whatsappLink(order.message)}
                  target="_blank"
                  rel="noreferrer"
                >
                  <Icon name="whatsapp" size={22} />
                  Send order on WhatsApp
                </a>
              </div>
            </Panel>
          )
        })}

        {toCheck.map((line) => (
          <Link key={line.product.id} to="/scan" className={styles.check}>
            <Icon name="camera" size={30} strokeWidth={2.2} />
            <span>
              <strong>Check {keepUnits(line.product.display_name)}</strong>
              <span className={styles.reason}>{line.reason}</span>
            </span>
          </Link>
        ))}

        {notMoving.length > 0 && (
          <p className={styles.notMoving}>
            <strong>Not sold in a month:</strong>{' '}
            {notMoving.map((p) => keepUnits(p.display_name)).join(', ')}
          </p>
        )}
      </div>
    </>
  )
}
