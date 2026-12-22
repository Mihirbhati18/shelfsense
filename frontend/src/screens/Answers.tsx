import type { Product, Scan, ScanItem } from '../api/client'
import { Crop } from '../components/Crop'
import { keepUnits } from '../format'
import styles from './Answers.module.css'

interface AnswersProps {
  photo: string
  scan: Scan
  picks: Record<number, Product>
  skipped: Set<number>
  busy: boolean
  onUndo: (items: ScanItem[], product: Product) => void
  /** Packets marked "none of these" were never saved: they only go back in the queue. */
  onAskAgain: (item: ScanItem) => void
}

/** Everything the shopkeeper has said about this shelf, each packet with its own undo. */
export function Answers({ photo, scan, picks, skipped, busy, onUndo, onAskAgain }: AnswersProps) {
  const groups = new Map<number, { product: Product; items: ScanItem[] }>()
  for (const item of scan.items) {
    const product = picks[item.id]
    if (!product) continue
    const group = groups.get(product.id) ?? { product, items: [] }
    group.items.push(item)
    groups.set(product.id, group)
  }
  const left = scan.items.filter((i) => skipped.has(i.id) && !picks[i.id])
  const total = [...groups.values()].reduce((sum, g) => sum + g.items.length, 0) + left.length
  if (total === 0) return null

  return (
    <details className={styles.answers}>
      <summary className={styles.summary}>
        <span>
          Your answers <span className={styles.total}>({total})</span>
        </span>
        <span className={styles.fix}>Fix a mistake</span>
      </summary>
      {[...groups.values()].map(({ product, items }) => {
        const name = keepUnits(product.display_name)
        return (
          <section key={product.id} className={styles.group} aria-label={`Answered ${product.display_name}`}>
            <h3 className={styles.name}>{name}</h3>
            <ul className={styles.packets}>
              {items.map((item) => (
                <li key={item.id} className={styles.packet}>
                  <Crop photo={photo} scan={scan} item={item} />
                  <button
                    type="button"
                    className={styles.undo}
                    disabled={busy}
                    onClick={() => onUndo([item], product)}
                  >
                    Undo
                  </button>
                </li>
              ))}
            </ul>
            {items.length > 1 && (
              <button
                type="button"
                className={styles.undo}
                disabled={busy}
                onClick={() => onUndo(items, product)}
              >
                Undo all {items.length}
              </button>
            )}
          </section>
        )
      })}
      {left.length > 0 && (
        <section className={styles.group} aria-label="Left out">
          <h3 className={styles.name}>Left out of the count</h3>
          <ul className={styles.packets}>
            {left.map((item) => (
              <li key={item.id} className={styles.packet}>
                <Crop photo={photo} scan={scan} item={item} />
                <button
                  type="button"
                  className={styles.undo}
                  disabled={busy}
                  onClick={() => onAskAgain(item)}
                >
                  Ask again
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </details>
  )
}
