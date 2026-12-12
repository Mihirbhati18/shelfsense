import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  api,
  ApiError,
  shopStore,
  whatsappLink,
  type DistributorOrder,
  type Reorder,
} from '../api/client'
import { Button } from '../components/Button'
import { Icon } from '../components/Icon'
import { Stepper } from '../components/Stepper'
import { EmptyState, ScreenHeader, Slip } from '../components/Surfaces'
import { keepUnits } from '../format'
import { orderMessage, perPack, sentStore } from '../orders'
import styles from './Orders.module.css'

type Load =
  | { state: 'loading' }
  | { state: 'error'; message: string }
  | { state: 'ready'; data: Reorder }

const today = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short' }).format(new Date())

function OrderSlip({
  shopId,
  order,
  onDelivered,
}: {
  shopId: number
  order: DistributorOrder
  onDelivered: () => void
}) {
  const lines = order.lines.filter((l) => l.urgency === 'order')
  const [chosen, setChosen] = useState<Record<number, number>>(() =>
    Object.fromEntries(lines.map((l) => [l.product.id, l.packs])),
  )
  const [sent, setSent] = useState(() => sentStore.has(order.distributor))
  const [confirming, setConfirming] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const message = orderMessage(order.distributor, lines, chosen)
  const anything = lines.some((l) => (chosen[l.product.id] ?? 0) > 0)

  async function delivered() {
    setSaving(true)
    setError(null)
    try {
      for (const line of lines) {
        const count = chosen[line.product.id] ?? 0
        if (count > 0) await api.recordDelivery(shopId, line.product.id, count * perPack(line))
      }
      sentStore.clear(order.distributor)
      onDelivered()
    } catch {
      setError('The delivery did not save. Check the connection and try again.')
      setSaving(false)
    }
  }

  return (
    <Slip label={`Order for ${order.distributor}`} stamp={sent ? 'Sent' : undefined}>
      <div className={styles.slipHead}>
        <h2 className={styles.distributor}>{order.distributor}</h2>
        <span className={styles.date}>{today}</span>
      </div>
      <ul className={styles.lines}>
        {lines.map((line) => {
          const count = chosen[line.product.id] ?? 0
          const each = perPack(line)
          return (
            <li key={line.product.id} className={styles.line}>
              <span className={styles.name}>
                <strong>{keepUnits(line.product.display_name)}</strong>
                <span className={styles.reason}>{line.reason}</span>
                {each > 1 && (
                  <span className={styles.pcs}>
                    {count * each}&nbsp;pcs ({each} in a pack)
                  </span>
                )}
              </span>
              <Stepper
                value={count}
                unit="pack"
                onChange={(v) => setChosen((c) => ({ ...c, [line.product.id]: v }))}
              />
            </li>
          )
        })}
      </ul>

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      <div className={styles.actions}>
        {anything ? (
          <a
            className={styles.whatsapp}
            href={whatsappLink(message)}
            target="_blank"
            rel="noreferrer"
            onClick={() => {
              sentStore.mark(order.distributor)
              setSent(true)
            }}
          >
            <Icon name="whatsapp" size={22} />
            {sent ? 'Send again on WhatsApp' : 'Send order on WhatsApp'}
          </a>
        ) : (
          <p className={styles.nothing}>Nothing to order from {order.distributor}.</p>
        )}
        {anything &&
          (confirming ? (
            <div className={styles.confirm}>
              <p>Did all of this arrive? It is added to your stock.</p>
              <div className={styles.confirmButtons}>
                <Button tone="go" disabled={saving} onClick={delivered}>
                  Yes, all arrived
                </Button>
                <Button tone="plain" disabled={saving} onClick={() => setConfirming(false)}>
                  Not yet
                </Button>
              </div>
            </div>
          ) : (
            <Button tone="plain" wide onClick={() => setConfirming(true)}>
              Mark as delivered
            </Button>
          ))}
      </div>
    </Slip>
  )
}

export function Orders() {
  const shopId = shopStore.get()
  const [load, setLoad] = useState<Load>({ state: 'loading' })
  const [delivered, setDelivered] = useState<string | null>(null)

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
              : 'The orders could not be loaded. Try again.',
        }),
      )
  }, [shopId])

  useEffect(fetchOrders, [fetchOrders])

  if (shopId === null) {
    return (
      <EmptyState
        title="Set up your shop first"
        body="Orders appear once ShelfSense knows your shop and has counted a shelf."
        action={
          <Link className={styles.linkButton} to="/shop">
            Set up shop
          </Link>
        }
      />
    )
  }

  if (load.state !== 'ready') {
    return (
      <>
        <ScreenHeader title="Orders" hindi="ऑर्डर" />
        {load.state === 'loading' ? (
          <p className={styles.status} role="status">
            Loading the orders
          </p>
        ) : (
          <div className={styles.status} role="alert">
            <p>{load.message}</p>
            <Button
              tone="plain"
              onClick={() => {
                setLoad({ state: 'loading' })
                fetchOrders()
              }}
            >
              Try again
            </Button>
          </div>
        )}
      </>
    )
  }

  const orders = load.data.orders.filter((o) => o.lines.some((l) => l.urgency === 'order'))
  return (
    <div className={styles.page}>
      <ScreenHeader
        title={orders.length === 1 ? '1 order slip' : `${orders.length} order slips`}
        hindi="ऑर्डर की पर्ची"
      />
      {delivered && (
        <p className={styles.done} role="status">
          <Icon name="check" strokeWidth={3} /> {delivered} delivery added to stock.
        </p>
      )}
      {orders.length === 0 ? (
        <EmptyState
          title="No orders to send"
          body="When something will run out before a delivery could arrive, a slip for its distributor appears here."
          action={
            <Link className={styles.linkButton} to="/stock">
              See stock
            </Link>
          }
        />
      ) : (
        <div className={styles.slips}>
          {orders.map((order) => (
            <OrderSlip
              key={`${order.distributor}|${order.lines.map((l) => `${l.product.id}:${l.packs}`).join(",")}`}
              shopId={shopId}
              order={order}
              onDelivered={() => {
                setDelivered(order.distributor)
                fetchOrders()
              }}
            />
          ))}
          <p className={styles.hint}>
            Change the packs before sending. The WhatsApp message uses your numbers.
          </p>
        </div>
      )}
    </div>
  )
}
