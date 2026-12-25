import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import type { Distributor, Product, PublicPage, Setup, ShopPage } from '../api/client'

const product = (id: number, name: string): Product => ({
  id,
  barcode: null,
  brand: name.split(' ')[0],
  product: name,
  variant: null,
  size: null,
  display_name: name,
  pack_type: 'single',
  units_per_pack: 1,
})
const maggi = product(1, 'Maggi Noodles')
const vim = product(2, 'Vim Bar')
const sharma: Distributor = {
  id: 9,
  name: 'Sharma Traders',
  lead_days: 2,
  products: [{ product: maggi, pack_size: 48 }],
}
const fresh: Setup = {
  products: 0,
  starter: 519,
  starter_loaded: false,
  distributors: 0,
  without_distributor: 0,
}

type Reply = { status?: number; body?: unknown }
type Call = { method: string; url: string; body: unknown }

function serve(routes: Record<string, Reply | (() => Reply)>) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      calls.push({
        method,
        url,
        body: typeof init?.body === 'string' ? JSON.parse(init.body) : init?.body,
      })
      const route = routes[`${method} ${url.replace('http://localhost:8000', '').split('?')[0]}`]
      const { status = 200, body = {} } = (typeof route === 'function' ? route() : route) ?? { status: 404 }
      return Promise.resolve({ ok: status < 400, status, statusText: 'x', json: async () => body })
    }),
  )
  return calls
}

function open(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

beforeEach(() => localStorage.setItem('shelfsense.shopId', '5'))

describe('Shop', () => {
  it('loads the common products and then says it is done', async () => {
    let loaded = false
    serve({
      'GET /shops/5': { body: { id: 5, name: 'Ramesh Kirana' } },
      'GET /shops/5/setup': () => ({
        body: loaded ? { ...fresh, products: 519, starter_loaded: true } : fresh,
      }),
      'POST /products/starter': () => {
        loaded = true
        return { body: { added: 519 } }
      },
    })
    open('/shop')
    await userEvent.click(await screen.findByRole('button', { name: 'Load products' }))
    expect(await screen.findByText(/519 products in the list/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Load products' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open Food Facts' })).toBeInTheDocument()
  })

  it('points out counted products that nobody supplies', async () => {
    serve({
      'GET /shops/5': { body: { id: 5, name: 'Ramesh Kirana' } },
      'GET /shops/5/setup': { body: { ...fresh, distributors: 1, without_distributor: 3 } },
    })
    open('/shop')
    expect(await screen.findByText(/3 counted products have none yet/)).toBeInTheDocument()
  })

  it('offers another try when the shop cannot be loaded', async () => {
    let tries = 0
    serve({
      'GET /shops/5': { body: { id: 5, name: 'Ramesh Kirana' } },
      'GET /shops/5/setup': () => (tries++ === 0 ? { status: 500 } : { body: fresh }),
    })
    open('/shop')
    await userEvent.click(await screen.findByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'Ramesh Kirana' })).toBeInTheDocument()
  })
})

describe('Distributors', () => {
  it('adds one, then opens it to choose products', async () => {
    const calls = serve({
      'GET /shops/5/distributors': { body: [sharma] },
      'POST /shops/5/distributors': { status: 201, body: sharma },
      'GET /shops/5/stock': { body: [] },
    })
    open('/shop/distributors')
    expect(await screen.findByRole('link', { name: /Sharma Traders/ })).toHaveTextContent(
      'Delivers in 2 days, 1 product',
    )
    await userEvent.click(screen.getByRole('button', { name: 'Add and choose products' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Type the distributor’s name')
    await userEvent.type(screen.getByLabelText('Name'), 'Sharma Traders')
    await userEvent.click(screen.getByRole('button', { name: 'One day more' }))
    await userEvent.click(screen.getByRole('button', { name: 'Add and choose products' }))
    expect(await screen.findByRole('heading', { name: 'What they bring' })).toBeInTheDocument()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ name: 'Sharma Traders', lead_days: 3 })
  })

  it('offers counted products nobody supplies, and saves packs', async () => {
    const calls = serve({
      'GET /shops/5/distributors': { body: [sharma] },
      'GET /shops/5/stock': { body: [{ product: maggi }, { product: vim }] },
      'PUT /shops/5/distributors/9': { body: sharma },
      'PUT /shops/5/distributors/9/products': { body: sharma },
    })
    open('/shop/distributors/9')
    const offers = await screen.findByRole('region', { name: 'Products to add' })
    expect(within(offers).getAllByRole('button')).toHaveLength(1) // Maggi has a distributor
    await userEvent.click(within(offers).getByRole('button', { name: 'Vim Bar' }))
    const packs = screen.getAllByLabelText('Pieces in one pack')
    await userEvent.tripleClick(packs[1])
    await userEvent.keyboard('12')
    await userEvent.click(screen.getByRole('button', { name: 'Remove Maggi Noodles' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save distributor' }))
    expect(await screen.findByRole('heading', { name: 'Distributors' })).toBeInTheDocument()
    expect(calls.find((c) => c.url.endsWith('/products'))?.body).toEqual([
      { product_id: 2, pack_size: 12 },
    ])
  })

  it('asks before removing a distributor', async () => {
    const calls = serve({
      'GET /shops/5/distributors': { body: [sharma] },
      'GET /shops/5/stock': { body: [] },
      'DELETE /shops/5/distributors/9': { body: sharma },
    })
    open('/shop/distributors/9')
    await userEvent.click(await screen.findByRole('button', { name: 'Remove this distributor' }))
    expect(calls.some((c) => c.method === 'DELETE')).toBe(false)
    await userEvent.click(screen.getByRole('button', { name: 'Yes, remove' }))
    expect(await screen.findByRole('heading', { name: 'Distributors' })).toBeInTheDocument()
    expect(calls.some((c) => c.method === 'DELETE')).toBe(true)
  })
})

describe('ImportList', () => {
  const csv = new File(['Name,Stock\nDolo,4'], 'stock.csv', { type: 'text/csv' })
  const found = {
    saved: false,
    new_products: 1,
    known_products: 1,
    with_stock: 2,
    examples: [{ name: 'Dolo 650', stock: 40 }],
    problem_count: 1,
    problems: [{ row: 3, message: 'no product name' }],
  }

  it('shows what was understood and saves only after a tap', async () => {
    let saves = 0
    const calls = serve({
      'POST /shops/5/import': () => ({ body: { ...found, saved: saves++ > 0 } }),
    })
    open('/shop/import')
    await userEvent.upload(screen.getByLabelText('CSV file'), csv)
    const preview = await screen.findByRole('region', { name: 'What was found' })
    expect(preview).toHaveTextContent('1 new, 1 already in the list, 2 with a stock number')
    expect(preview).toHaveTextContent('Row 3: no product name')
    expect(calls.map((c) => c.url.split('?')[1])).toEqual(['save=false'])
    await userEvent.click(within(preview).getByRole('button', { name: 'Save 2 products' }))
    expect(await screen.findByText(/2 products saved/)).toBeInTheDocument()
    expect(calls[1].url).toContain('save=true')
  })

  it('says why a file cannot be used', async () => {
    serve({
      'POST /shops/5/import': { status: 400, body: { detail: 'no column with product names' } },
    })
    open('/shop/import')
    await userEvent.upload(screen.getByLabelText('CSV file'), csv)
    expect(await screen.findByRole('alert')).toHaveTextContent('no column with product names')
  })
})

describe('PageSettings', () => {
  const page = (over: Partial<ShopPage> = {}): ShopPage => ({
    open: false,
    code: null,
    whatsapp: null,
    products: [
      { product: maggi, label: 'available', hidden: false },
      { product: vim, label: 'ask', hidden: false },
    ],
    ...over,
  })
  const shop = { 'GET /shops/5': { body: { id: 5, name: 'Ramesh Kirana' } } }
  const puts = (calls: Call[]) => calls.filter((c) => c.method === 'PUT').map((c) => c.body)

  it('has no link until the shopkeeper opens the page', async () => {
    const calls = serve({
      ...shop,
      'GET /shops/5/page': { body: page() },
      'PUT /shops/5/page': { body: page({ open: true, code: 'abc123' }) },
    })
    open('/shop/page')
    await userEvent.click(await screen.findByRole('button', { name: 'Open the page' }))
    expect(await screen.findByRole('img', { name: 'QR code for your page' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'localhost:3000/s/abc123' })).toBeInTheDocument()
    expect(puts(calls)).toEqual([{ open: true, whatsapp: null, hidden: [] }])
  })

  it('hides a product and keeps the rest of the settings', async () => {
    const opened = page({ open: true, code: 'abc123', whatsapp: '919876543210' })
    const calls = serve({
      ...shop,
      'GET /shops/5/page': { body: opened },
      'PUT /shops/5/page': {
        body: { ...opened, products: [opened.products[0], { ...opened.products[1], hidden: true }] },
      },
    })
    open('/shop/page')
    await userEvent.click(await screen.findByRole('checkbox', { name: /Vim Bar/ }))
    expect(await screen.findByRole('heading', { name: '1 of 2 on the page' })).toBeInTheDocument()
    expect(puts(calls)).toEqual([{ open: true, whatsapp: '919876543210', hidden: [2] }])
  })

  it('explains a number that is too short', async () => {
    serve({ ...shop, 'GET /shops/5/page': { body: page() }, 'PUT /shops/5/page': { status: 422 } })
    open('/shop/page')
    await userEvent.type(await screen.findByLabelText('WhatsApp number for customers'), '123')
    await userEvent.click(screen.getByRole('button', { name: 'Save number' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Type 10 digits')
  })

  it('warns before the old link stops working', async () => {
    const calls = serve({
      ...shop,
      'GET /shops/5/page': { body: page({ open: true, code: 'old' }) },
      'POST /shops/5/page/new-link': { body: page({ open: true, code: 'new' }) },
    })
    open('/shop/page')
    await userEvent.click(await screen.findByRole('button', { name: 'Make a new link' }))
    expect(screen.getByText(/every printed QR code will stop working/)).toBeInTheDocument()
    expect(calls.some((c) => c.method === 'POST')).toBe(false)
    await userEvent.click(screen.getByRole('button', { name: 'Yes, new link' }))
    expect(await screen.findByRole('link', { name: 'localhost:3000/s/new' })).toBeInTheDocument()
  })
})

describe('CustomerPage', () => {
  const live: PublicPage = {
    shop: 'Ramesh Kirana',
    whatsapp: '919876543210',
    checked_days_ago: 1,
    items: [
      { name: 'Maggi Noodles', label: 'available' },
      { name: 'Vim Bar', label: 'ask' },
    ],
  }

  it('groups products by label, without the shop menu', async () => {
    localStorage.clear() // a customer's phone knows nothing about the shop
    serve({ 'GET /public/abc': { body: live } })
    open('/s/abc')
    expect(await screen.findByRole('heading', { name: 'Ramesh Kirana' })).toBeInTheDocument()
    expect(screen.getByText('Stock last checked yesterday')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Available' })).toHaveTextContent('Maggi Noodles')
    expect(screen.getByRole('region', { name: 'Ask the shop' })).toHaveTextContent('Vim Bar')
    expect(screen.queryByRole('region', { name: 'Few left' })).not.toBeInTheDocument()
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ask about Vim Bar on WhatsApp' })).toHaveAttribute(
      'href',
      `https://wa.me/919876543210?text=${encodeURIComponent('Hello Ramesh Kirana, do you have Vim Bar?')}`,
    )
  })

  it('lets a customer search, and ask for what is not listed', async () => {
    serve({ 'GET /public/abc': { body: live } })
    open('/s/abc')
    const search = await screen.findByLabelText('What are you looking for?')
    await userEvent.type(search, 'vim')
    expect(screen.queryByText('Maggi Noodles')).not.toBeInTheDocument()
    await userEvent.type(search, 'to')
    expect(screen.getByText(/is not on this page/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ask on WhatsApp' })).toBeInTheDocument()
  })

  it('says when the page is closed, and when the connection failed', async () => {
    serve({ 'GET /public/down': { status: 500 } })
    open('/s/gone')
    expect(await screen.findByRole('heading', { name: 'This page is not open' })).toBeInTheDocument()
    open('/s/down')
    expect(
      await screen.findByRole('heading', { name: 'The page could not be loaded' }),
    ).toBeInTheDocument()
  })
})
