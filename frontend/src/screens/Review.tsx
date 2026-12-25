import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, shopStore, type Product, type Scan, type ScanItem } from '../api/client'
import { Button } from '../components/Button'
import { Crop } from '../components/Crop'
import { Icon } from '../components/Icon'
import { Level } from '../components/Level'
import { Stepper } from '../components/Stepper'
import { EmptyState, ScreenHeader } from '../components/Surfaces'
import { keepUnits } from '../format'
import { Answers } from './Answers'
import styles from './Review.module.css'
import { Teach } from './Teach'

// A new shop's first photo can be mostly untaught: ask about a few, not all.
const RED_SHOWN = 3

type Load = { state: 'loading' } | { state: 'error' } | { state: 'ready'; scan: Scan }

/** The product an item now stands for: the shopkeeper's pick, else a sure or likely guess. */
function chosenProduct(item: ScanItem, picks: Record<number, Product>): Product | null {
  if (picks[item.id]) return picks[item.id]
  return item.level === 'red' ? null : item.product
}

export function Review() {
  const { scanId } = useParams()
  const location = useLocation()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const shopId = shopStore.get()
  const id = Number(scanId)
  const [load, setLoad] = useState<Load>({ state: 'loading' })
  const [picks, setPicks] = useState<Record<number, Product>>({})
  // Items the shopkeeper said are none of the suggestions: left out of the count.
  const [skipped, setSkipped] = useState<Set<number>>(new Set())
  const [allRed, setAllRed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [hidden, setHidden] = useState<Record<number, number>>({})
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [learned, setLearned] = useState<string | null>(null)

  const photo =
    (location.state as { photoUrl?: string } | null)?.photoUrl ??
    (shopId !== null ? api.scanImageUrl(shopId, id) : '')

  useEffect(() => {
    if (shopId === null || Number.isNaN(id)) return
    api
      .getScan(shopId, id)
      .then((scan) => {
        setLoad({ state: 'ready', scan })
        const already: Record<number, Product> = {}
        for (const item of scan.items) {
          if (item.confirmed_product) already[item.id] = item.confirmed_product
        }
        setPicks(already)
      })
      .catch(() => setLoad({ state: 'error' }))
  }, [id, shopId])

  const scan = load.state === 'ready' ? load.scan : null
  const groups = useMemo(() => {
    const items = scan?.items ?? []
    return {
      green: items.filter((i) => i.level === 'green'),
      yellow: items.filter((i) => i.level === 'yellow'),
      red: items.filter((i) => i.level === 'red'),
    }
  }, [scan])

  const counts = useMemo(() => {
    const byProduct = new Map<number, { product: Product; visible: number }>()
    for (const item of scan?.items ?? []) {
      if (skipped.has(item.id)) continue
      const product = chosenProduct(item, picks)
      if (!product) continue
      const entry = byProduct.get(product.id) ?? { product, visible: 0 }
      entry.visible += 1
      byProduct.set(product.id, entry)
    }
    return [...byProduct.values()]
  }, [scan, picks, skipped])

  if (shopId === null || load.state === 'error') {
    return (
      <EmptyState
        title="This scan could not be opened"
        body="It may belong to another shop, or the server is not answering."
        action={<Link to="/scan">Scan again</Link>}
      />
    )
  }
  if (!scan) {
    return (
      <p className={styles.status} role="status">
        Opening the scan
      </p>
    )
  }

  async function confirm(item: ScanItem, product: Product) {
    await api.confirmItem(shopId!, scan!.id, item.id, product.id)
    setPicks((current) => ({ ...current, [item.id]: product }))
  }

  // Naming a packet is a step in the browser history, so the phone's back button closes it.
  function openTeach(item: ScanItem) {
    navigate(`?add=${item.id}`, { state: location.state })
  }

  /** Save an answer for a packet the app did not know, and use it on the rest of the shelf. */
  async function answer(item: ScanItem, product: Product, barcode?: string) {
    await api.confirmItem(shopId!, scan!.id, item.id, product.id, barcode)
    setPicks((current) => ({ ...current, [item.id]: product }))
    setSaved(false)
    const name = keepUnits(product.display_name)
    let message = `Saved as ${name}. The app will look for it from now on.`
    try {
      const again = await api.recheckScan(shopId!, scan!.id)
      const before = new Map(scan!.items.map((i) => [i.id, i.level]))
      const news = again.items.filter((i) => i.level !== before.get(i.id))
      if (news.length > 0) {
        message = `Saved as ${name}. ${news.length} more on this shelf can be named now.`
        // The app has a new idea about these, so ask again even after an earlier "No".
        setSkipped((current) => new Set([...current].filter((i) => !news.some((n) => n.id === i))))
      }
      setLoad({ state: 'ready', scan: again })
    } catch {
      /* the answer is saved; the other packets can still be named by hand */
    }
    setLearned(message)
  }

  async function undo(items: ScanItem[], product: Product) {
    const ids = items.map((i) => i.id)
    const again = await api.undoAnswers(shopId!, scan!.id, ids)
    setPicks((current) =>
      Object.fromEntries(Object.entries(current).filter(([itemId]) => !ids.includes(Number(itemId)))),
    )
    setLoad({ state: 'ready', scan: again })
    const what = ids.length === 1 ? 'that photo' : `those ${ids.length} photos`
    setLearned(
      `Undone. The app forgot ${what} of ${keepUnits(product.display_name)}.` +
        (saved ? ' Save the count again to correct your stock.' : ''),
    )
    setSaved(false)
    window.scrollTo(0, 0)
  }

  function askAgain(item: ScanItem) {
    setSkipped((current) => new Set([...current].filter((i) => i !== item.id)))
    setSaved(false)
  }

  async function run(task: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await task()
    } catch {
      setError('That did not save. Check the connection and try again.')
    } finally {
      setBusy(false)
    }
  }

  const greenLeft = groups.green.filter((i) => !picks[i.id] && i.product)
  const yellowLeft = groups.yellow.filter((i) => !picks[i.id] && !skipped.has(i.id))
  // Packets with a best guess come first: they take one tap.
  const redLeft = groups.red
    .filter((i) => !picks[i.id] && !skipped.has(i.id))
    .sort((a, b) => Number(b.options.length > 0) - Number(a.options.length > 0))
  const redNamed = groups.red.filter((i) => picks[i.id]).length
  const total = scan.items.length

  const adding = scan.items.find((i) => String(i.id) === params.get('add') && !picks[i.id])
  if (adding) {
    return (
      <Teach
        key={adding.id}
        photo={photo}
        scan={scan}
        item={adding}
        onAnswer={async (product, barcode) => {
          await answer(adding, product, barcode)
          navigate(-1)
        }}
        onClose={() => navigate(-1)}
      />
    )
  }

  return (
    <div className={styles.page}>
      <ScreenHeader
        context="Shelf photo"
        title={total === 1 ? '1 packet on this shelf' : `${total} packets on this shelf`}
        hindi={`${total} पैकेट मिले`}
      >
        <Link to="/scan" className={styles.back} aria-label="Back to the camera">
          <Icon name="back" />
        </Link>
      </ScreenHeader>

      <div className={styles.photo} style={{ aspectRatio: `${scan.width} / ${scan.height}` }}>
        <img src={photo} alt="The shelf photo" className={styles.photoImg} />
        {scan.items.map((item) => (
          <span
            key={item.id}
            aria-hidden="true"
            className={`${styles.box} ${styles[picks[item.id] ? 'done' : item.level]}`}
            style={{
              left: `${(item.box.x1 / scan.width) * 100}%`,
              top: `${(item.box.y1 / scan.height) * 100}%`,
              width: `${((item.box.x2 - item.box.x1) / scan.width) * 100}%`,
              height: `${((item.box.y2 - item.box.y1) / scan.height) * 100}%`,
            }}
          />
        ))}
      </div>

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
      {learned && (
        <p className={styles.learned} role="status">
          <Icon name="check" strokeWidth={3} />
          <span>{learned}</span>
        </p>
      )}

      {groups.green.length > 0 && (
        <section className={styles.sure} aria-label="Sure">
          <span className={styles.count}>{groups.green.length}</span>
          <div className={styles.grow}>
            <h2 className={styles.stripTitle}>Sure</h2>
            <p className={styles.names}>
              {[...new Set(groups.green.map((i) => i.product?.display_name).filter(Boolean))]
                .map((n) => keepUnits(n as string))
                .join(', ')}
            </p>
          </div>
          {greenLeft.length > 0 ? (
            <Button
              tone="plain"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  for (const item of greenLeft) await confirm(item, item.product!)
                })
              }
            >
              Confirm all
            </Button>
          ) : (
            <span className={styles.doneMark}>
              <Icon name="check" strokeWidth={3} /> Confirmed
            </span>
          )}
        </section>
      )}

      {yellowLeft.length > 0 && (
        <section className={styles.pick} aria-label="Pick the right one">
          <div className={styles.pickHead}>
            <span className={styles.count}>{yellowLeft.length}</span>
            <h2 className={styles.stripTitle}>Pick the right one</h2>
          </div>
          {yellowLeft.map((item) => {
            const choices = item.options.length ? item.options : item.product ? [item.product] : []
            return (
              <div key={item.id} className={styles.question}>
                <Crop photo={photo} scan={scan} item={item} />
                <div className={styles.choices}>
                  <Level level="yellow" />
                  {choices.map((product) => (
                    <button
                      key={product.id}
                      type="button"
                      className={styles.choice}
                      disabled={busy}
                      onClick={() => run(() => confirm(item, product))}
                    >
                      {keepUnits(product.display_name)}
                    </button>
                  ))}
                  <div className={styles.links}>
                    <button
                      type="button"
                      className={styles.none}
                      disabled={busy}
                      onClick={() => setSkipped((current) => new Set(current).add(item.id))}
                    >
                      None of these
                    </button>
                    <button
                      type="button"
                      className={styles.none}
                      disabled={busy}
                      onClick={() => openTeach(item)}
                    >
                      Say what it is
                    </button>
                  </div>
                </div>
              </div>
            )
          })}
        </section>
      )}

      {groups.red.length > redNamed && (
        <section className={styles.retake} aria-label="Not taught yet">
          <div className={styles.retakeHead}>
            <span className={`${styles.count} ${styles.countStop}`}>{groups.red.length - redNamed}</span>
            <div className={styles.grow}>
              <h2 className={styles.stripTitle}>Not taught yet</h2>
              <p className={styles.names}>
                Products this shop has not taught, or a blurry photo. They are not counted until
                you say what they are.
              </p>
            </div>
            <Link to="/scan" className={styles.retakeLink}>
              Retake
            </Link>
          </div>
          {(allRed ? redLeft : redLeft.slice(0, RED_SHOWN)).map((item) => {
            const guess = item.options.at(0)
            return (
              <div key={item.id} className={styles.question}>
                <Crop photo={photo} scan={scan} item={item} />
                <div className={styles.choices}>
                  {item.options.length > 1 ? (
                    <>
                      <p className={styles.guess}>Is it one of these?</p>
                      {item.options.map((product) => (
                        <button
                          key={product.id}
                          type="button"
                          className={styles.choice}
                          disabled={busy}
                          onClick={() => run(() => answer(item, product))}
                        >
                          {keepUnits(product.display_name)}
                        </button>
                      ))}
                      <div className={styles.links}>
                        <button
                          type="button"
                          className={styles.none}
                          disabled={busy}
                          onClick={() => setSkipped((current) => new Set(current).add(item.id))}
                        >
                          None of these
                        </button>
                        <button
                          type="button"
                          className={styles.none}
                          disabled={busy}
                          onClick={() => openTeach(item)}
                        >
                          Say what it is
                        </button>
                      </div>
                    </>
                  ) : guess ? (
                    <>
                      <p className={styles.guess}>Is it {keepUnits(guess.display_name)}?</p>
                      <div className={styles.yesNo}>
                        <button
                          type="button"
                          className={styles.choice}
                          disabled={busy}
                          onClick={() => run(() => answer(item, guess))}
                        >
                          Yes
                        </button>
                        <button
                          type="button"
                          className={styles.choice}
                          disabled={busy}
                          onClick={() => setSkipped((current) => new Set(current).add(item.id))}
                        >
                          No
                        </button>
                      </div>
                      <button
                        type="button"
                        className={styles.none}
                        disabled={busy}
                        onClick={() => openTeach(item)}
                      >
                        Add this product
                      </button>
                    </>
                  ) : (
                    <button type="button" className={styles.choice} disabled={busy} onClick={() => openTeach(item)}>
                      Add this product
                    </button>
                  )}
                </div>
              </div>
            )
          })}
          {!allRed && redLeft.length > RED_SHOWN && (
            <button type="button" className={styles.more} onClick={() => setAllRed(true)}>
              Show {redLeft.length - RED_SHOWN} more
            </button>
          )}
        </section>
      )}

      <Answers
        photo={photo}
        scan={scan}
        picks={picks}
        skipped={skipped}
        busy={busy}
        onUndo={(items, product) => void run(() => undo(items, product))}
        onAskAgain={askAgain}
      />

      {counts.length > 0 && (
        <section className={styles.hidden} aria-label="Packets the photo cannot see">
          <h2 className={styles.hiddenTitle}>Anything behind the front row?</h2>
          <p className={styles.names}>Add packets the photo cannot see, then save the count.</p>
          <ul className={styles.countList}>
            {counts.map(({ product, visible }) => (
              <li key={product.id} className={styles.countRow}>
                <span className={styles.grow}>
                  <strong>{keepUnits(product.display_name)}</strong>
                  <span className={styles.seen}>
                    {visible} seen, {visible + (hidden[product.id] ?? 0)} in total
                  </span>
                </span>
                <Stepper
                  value={hidden[product.id] ?? 0}
                  unit="hidden packet"
                  onChange={(v) => setHidden((h) => ({ ...h, [product.id]: v }))}
                />
              </li>
            ))}
          </ul>
          {saved ? (
            <p className={styles.saved} role="status">
              <Icon name="check" strokeWidth={3} /> Count saved. <Link to="/">See today's orders</Link>
            </p>
          ) : (
            <Button
              wide
              disabled={busy}
              onClick={() =>
                run(async () => {
                  const extra = Object.fromEntries(Object.entries(hidden).filter(([, v]) => v > 0))
                  await api.saveCounts(shopId, scan.id, extra, [...skipped])
                  setSaved(true)
                })
              }
            >
              {yellowLeft.length > 0 ? 'Save count with best guesses' : 'Save count'}
            </Button>
          )}
        </section>
      )}
    </div>
  )
}
