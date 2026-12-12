import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import type { OrderLine, Product, Reorder, StockRow } from '../api/client'
import { orderMessage } from '../orders'
import { stockNote } from '../stock'

const product = (id: number, name: string, pack_type = 'single'): Product => ({
  id,
  barcode: null,
  brand: name.split(' ')[0],
  product: name,
  variant: null,
  size: null,
  display_name: name,
  pack_type,
  units_per_pack: 1,
})

const salt = product(1, 'Tata Salt 1 kg')
const maggi = product(2, 'Maggi Noodles 70 g', 'carton')
const dettol = product(3, 'Dettol 125 ml')

const line = (p: Product, packs: number, units: number, urgency: OrderLine['urgency'] = 'order'): OrderLine => ({
  product: p,
  urgency,
  packs,
  units,
  days_left: 1.5,
  reason: 'About 3 left, selling about 2.0 a day.',
})

const reorder: Reorder = {
  orders: [
    {
      distributor: 'Sharma Traders',
      lines: [line(salt, 2, 2), line(maggi, 1, 24), line(dettol, 0, 0, 'check')],
      message: 'server text',
    },
  ],
  not_moving: [],
}

function json(body: unknown, ok = true) {
  return Promise.resolve({ ok, status: ok ? 200 : 500, statusText: 'x', json: async () => body })
}

function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

beforeEach(() => {
  localStorage.setItem('shelfsense.shopId', '5')
})

describe('orderMessage', () => {
  it('uses the chosen packs and skips zero lines', () => {
    const lines = [line(salt, 2, 2), line(maggi, 1, 24)]
    expect(orderMessage('Sharma Traders', lines, { 1: 0, 2: 3 })).toBe(
      'Order for Sharma Traders:\n- Maggi Noodles 70 g: 3 packs (72 pcs)\nThank you',
    )
  })
})

describe('Orders', () => {
  it('shows a slip, edits packs into the WhatsApp text, stamps it sent', async () => {
    vi.stubGlobal('fetch', vi.fn(() => json(reorder)))
    renderAt('/orders')
    const slip = await screen.findByRole('region', { name: 'Order for Sharma Traders' })
    expect(screen.getByRole('heading', { name: '1 order slip' })).toBeInTheDocument()
    expect(within(slip).getByText(/24\spcs \(24 in a pack\)/)).toBeInTheDocument()
    expect(within(slip).queryByText(/Dettol/)).not.toBeInTheDocument() // a check, not an order

    const maggiRow = within(slip).getByText(/^Maggi Noodles 70\sg$/).closest('li')!
    await userEvent.click(within(maggiRow).getByRole('button', { name: 'One pack more' }))
    expect(within(maggiRow).getByText(/48\spcs/)).toBeInTheDocument()

    const send = within(slip).getByRole('link', { name: 'Send order on WhatsApp' })
    const text = decodeURIComponent(send.getAttribute('href')!.split('text=')[1])
    expect(text).toContain('- Maggi Noodles 70 g: 2 packs (48 pcs)')
    expect(text).toContain('- Tata Salt 1 kg: 2 packs (2 pcs)')

    send.addEventListener('click', (e) => e.preventDefault())
    await userEvent.click(send)
    expect(within(slip).getByText('Sent')).toBeInTheDocument()
    expect(within(slip).getByRole('link', { name: 'Send again on WhatsApp' })).toBeInTheDocument()
  })

  it('asks before marking delivered, then adds the packs to stock', async () => {
    const calls: Array<{ url: string; body?: string }> = []
    let delivered = false
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, init?: RequestInit) => {
        calls.push({ url, body: init?.body as string | undefined })
        if (url.endsWith('/stock/events')) {
          delivered = true
          return json({ id: 1 })
        }
        return json(delivered ? { orders: [], not_moving: [] } : reorder)
      }),
    )
    renderAt('/orders')
    const slip = await screen.findByRole('region', { name: 'Order for Sharma Traders' })
    await userEvent.click(within(slip).getByRole('button', { name: 'Mark as delivered' }))
    expect(within(slip).getByText(/Did all of this arrive/)).toBeInTheDocument()
    await userEvent.click(within(slip).getByRole('button', { name: 'Yes, all arrived' }))

    expect(await screen.findByText(/Sharma Traders delivery added to stock/)).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'No orders to send' })).toBeInTheDocument()
    const events = calls.filter((c) => c.url.endsWith('/shops/5/stock/events')).map((c) => JSON.parse(c.body!))
    expect(events).toEqual([
      { product_id: 1, kind: 'stock_in', quantity: 2 },
      { product_id: 2, kind: 'stock_in', quantity: 24 },
    ])
  })
})

const row = (p: Product, over: Partial<StockRow>): StockRow => ({
  product: p,
  expected: 10,
  low: 8,
  high: 12,
  per_day: 1.5,
  rate_source: 'sales',
  days_left: 6,
  last_count: 12,
  days_since_count: 1,
  stale: false,
  anomalies: [],
  ...over,
})

describe('Stock', () => {
  it('lists products, soonest to run out first, with ranges and search', async () => {
    const rows = [
      row(salt, {}),
      row(maggi, { expected: 3.2, low: 2, high: 4.6, days_left: 1.6 }),
      row(dettol, { expected: 0.3, low: 0, high: 1, days_left: 0.2 }),
    ]
    vi.stubGlobal('fetch', vi.fn(() => json(rows)))
    renderAt('/stock')
    expect(await screen.findByRole('heading', { name: '3 products' })).toBeInTheDocument()
    expect(screen.getByText('2 running out soon')).toBeInTheDocument()
    const items = screen.getAllByRole('listitem').map((li) => li.textContent)
    expect(items[0]).toMatch(/Dettol.*Runs out today.*May be out/)
    expect(items[1]).toMatch(/Maggi.*Runs out in about 2 days.*about 3.*2 to 5/)
    expect(items[2]).toMatch(/Tata Salt.*Selling about 1\.5 a day.*about 10.*8 to 12/)

    await userEvent.type(screen.getByLabelText('Find a product'), 'salt')
    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    await userEvent.clear(screen.getByLabelText('Find a product'))
    await userEvent.type(screen.getByLabelText('Find a product'), 'ghee')
    expect(screen.getByText('Nothing matches "ghee".')).toBeInTheDocument()
  })

  it('invites a first photo when nothing is counted', async () => {
    vi.stubGlobal('fetch', vi.fn(() => json([])))
    renderAt('/stock')
    expect(await screen.findByRole('heading', { name: 'Nothing counted yet' })).toBeInTheDocument()
  })
})

describe('stockNote', () => {
  it('puts the most useful fact first', () => {
    expect(stockNote(row(salt, { expected: null })).text).toBe('Not counted yet')
    expect(stockNote(row(salt, { stale: true, days_since_count: 12 })).text).toBe(
      'Counted 12 days ago: photograph to check',
    )
    expect(stockNote(row(salt, { per_day: null })).text).toBe('No sales seen yet')
  })
})
