import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import type { Product, Scan, ScanItem } from '../api/client'

const product = (id: number, name: string, barcode: string | null = null): Product => ({
  id,
  barcode,
  brand: name.split(' ')[0],
  product: name,
  variant: null,
  size: null,
  display_name: name,
  pack_type: 'single',
  units_per_pack: 1,
})

const CODE = '8901764032905'
const rin = product(7, 'Rin Bar', CODE)
const vim = product(8, 'Vim Bar')

const red = (id: number, options: Product[] = []): ScanItem => ({
  id,
  box: { x1: id * 100, y1: 10, x2: id * 100 + 80, y2: 200 },
  level: 'red',
  product: null,
  similarity: 0,
  options,
  reasons: [],
  confirmed_product_id: null,
  confirmed_product: null,
})

const scan: Scan = {
  id: 42,
  shop_id: 5,
  width: 800,
  height: 400,
  duration_ms: 1200,
  created_at: '2026-12-22T10:00:00Z',
  items: [red(1), red(2)],
  counts: {},
  levels: { red: 2 },
}

interface Reply {
  status?: number
  body?: unknown
}
type Call = { url: string; body: unknown }

/** A stand-in server: each route is matched by "METHOD path ending", first match wins. */
function serve(routes: Record<string, Reply | (() => Reply)>) {
  const calls: Call[] = []
  const all: typeof routes = {
    'GET /scans/42': { body: scan },
    'POST /recheck': { body: scan },
    'POST /confirm': { body: {} },
    ...routes,
  }
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      calls.push({ url, body: typeof init?.body === 'string' ? JSON.parse(init.body) : init?.body })
      const key = Object.keys(all).find((k) => {
        const [verb, path] = k.split(' ')
        return verb === method && url.split('?')[0].endsWith(path)
      })
      const route = key ? all[key] : { status: 404 }
      const { status = 200, body = {} } = typeof route === 'function' ? route() : route
      return Promise.resolve({ ok: status < 400, status, statusText: 'x', json: async () => body })
    }),
  )
  return calls
}

async function openTeach() {
  render(
    <MemoryRouter initialEntries={['/review/42']}>
      <App />
    </MemoryRouter>,
  )
  const [first] = await screen.findAllByRole('button', { name: 'Add this product' })
  await userEvent.click(first)
  expect(screen.getByRole('heading', { name: 'What is this packet?' })).toBeInTheDocument()
}

const photo = () => new File(['x'], 'bars.jpg', { type: 'image/jpeg' })
const confirms = (calls: Call[]) => calls.filter((c) => c.url.endsWith('/confirm'))

beforeEach(() => {
  localStorage.setItem('shelfsense.shopId', '5')
})

describe('Teach', () => {
  it('names a packet from a barcode photo and offers the others it now recognises', async () => {
    const calls = serve({
      'POST /barcodes/read': { body: { barcode: CODE } },
      [`GET /products/barcode/${CODE}`]: { body: rin },
      'POST /recheck': {
        body: {
          ...scan,
          items: [
            { ...red(1), confirmed_product_id: 7, confirmed_product: rin },
            { ...red(2, [rin]), level: 'yellow', product: rin },
          ],
        },
      },
    })
    await openTeach()
    await userEvent.upload(screen.getByLabelText('Photo of the barcode'), photo())
    const match = await screen.findByRole('region', { name: 'Barcode match' })
    expect(match).toHaveTextContent('Rin Bar')
    expect(confirms(calls)).toHaveLength(0) // nothing is taught before the Yes
    await userEvent.click(within(match).getByRole('button', { name: 'Yes, save it' }))

    expect(await screen.findByText(/Saved as Rin Bar\. 1 more on this shelf/)).toBeInTheDocument()
    expect(confirms(calls)[0].url).toContain('/items/1/confirm')
    expect(confirms(calls)[0].body).toEqual({ product_id: 7, barcode: CODE })
    const pick = screen.getByRole('region', { name: 'Pick the right one' })
    expect(within(pick).getByRole('button', { name: 'Rin Bar' })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Not taught yet' })).not.toBeInTheDocument()
    expect(screen.getByText('2 seen, 2 in total')).toBeInTheDocument()
  })

  it('teaches nothing when the barcode was on another packet', async () => {
    const calls = serve({
      'POST /barcodes/read': { body: { barcode: CODE } },
      [`GET /products/barcode/${CODE}`]: { body: rin },
    })
    await openTeach()
    await userEvent.upload(screen.getByLabelText('Photo of the barcode'), photo())
    const match = await screen.findByRole('region', { name: 'Barcode match' })
    await userEvent.click(within(match).getByRole('button', { name: 'No' }))
    expect(match).not.toBeInTheDocument()
    expect(confirms(calls)).toHaveLength(0)
  })

  it('finds a product by name, without claiming a barcode', async () => {
    const calls = serve({ 'GET /products': { body: [{ product: vim }] } })
    await openTeach()
    await userEvent.type(screen.getByLabelText(/type its name/), 'vim')
    await userEvent.click(await screen.findByRole('button', { name: 'Vim Bar' }))
    expect(await screen.findByText(/Saved as Vim Bar/)).toBeInTheDocument()
    expect(confirms(calls)[0].body).toEqual({ product_id: 8 })
    expect(screen.getByRole('region', { name: 'Not taught yet' })).toHaveTextContent('1')
  })

  it('adds a product that is not in the list, keeping the barcode that was typed', async () => {
    const calls = serve({
      'GET /products': { body: [] },
      'POST /products': { status: 201, body: rin },
    })
    await openTeach()
    const search = screen.getByLabelText(/type its name/)
    await userEvent.type(search, '8901 7640 32905')
    await userEvent.click(screen.getByRole('button', { name: 'Find this barcode' }))
    expect(await screen.findByText(/is not in the list yet/)).toBeInTheDocument()
    await userEvent.type(search, 'Bar')
    expect(await screen.findByText(/Nothing in the list matches/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Add a new product' }))
    expect(screen.getByLabelText(/^Barcode/)).toHaveValue(CODE)
    expect(screen.getByLabelText('Name')).toHaveValue('Bar')
    await userEvent.click(screen.getByRole('button', { name: 'Save product' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Fill in the brand')
    await userEvent.type(screen.getByLabelText('Brand'), 'Rin')
    await userEvent.type(screen.getByLabelText(/^Size/), '250 g')
    await userEvent.click(screen.getByRole('button', { name: 'Save product' }))

    expect(await screen.findByText(/Saved as Rin Bar/)).toBeInTheDocument()
    const created = calls.find((c) => c.url.endsWith('/products') && c.body)
    expect(created?.body).toEqual({ brand: 'Rin', product: 'Bar', size: '250 g', barcode: CODE })
    expect(confirms(calls)[0].body).toEqual({ product_id: 7, barcode: CODE })
  })

  it('does not add the product twice when the answer has to be saved again', async () => {
    let tries = 0
    const calls = serve({
      'POST /products': { status: 201, body: vim },
      'POST /confirm': () => ({ status: tries++ === 0 ? 500 : 200 }),
    })
    await openTeach()
    await userEvent.click(screen.getByRole('button', { name: 'Add a new product' }))
    await userEvent.type(screen.getByLabelText('Brand'), 'Vim')
    await userEvent.type(screen.getByLabelText('Name'), 'Bar')
    await userEvent.click(screen.getByRole('button', { name: 'Save product' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('did not save')
    await userEvent.click(screen.getByRole('button', { name: 'Save product' }))
    expect(await screen.findByText(/Saved as Vim Bar/)).toBeInTheDocument()
    expect(calls.filter((c) => c.url.endsWith('/products'))).toHaveLength(1)
  })

  it('points to the existing product instead of making a duplicate', async () => {
    serve({ 'POST /products': { status: 409 }, 'GET /products': { body: [{ product: vim }] } })
    await openTeach()
    await userEvent.click(screen.getByRole('button', { name: 'Add a new product' }))
    await userEvent.type(screen.getByLabelText('Brand'), 'Vim')
    await userEvent.type(screen.getByLabelText('Name'), 'Bar')
    await userEvent.click(screen.getByRole('button', { name: 'Save product' }))
    expect(await screen.findByText(/already in the list/)).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Vim Bar' })).toBeInTheDocument()
  })

  it('says what to do when the barcode cannot be read or a digit is wrong', async () => {
    serve({ 'POST /barcodes/read': { status: 404 }, 'GET /products/barcode/8901764032901': { status: 400 } })
    await openTeach()
    await userEvent.upload(screen.getByLabelText('Photo of the barcode'), photo())
    expect(await screen.findByRole('alert')).toHaveTextContent('Go closer')
    await userEvent.type(screen.getByLabelText(/type its name/), '8901764032901')
    await userEvent.click(screen.getByRole('button', { name: 'Find this barcode' }))
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Check the digits'))
  })

  it('undoes a wrong answer, forgets it and asks to save the count again', async () => {
    const wrong = { ...scan, items: [{ ...red(1), confirmed_product_id: 7, confirmed_product: rin }, red(2)] }
    const calls = serve({
      'GET /scans/42': { body: wrong },
      'POST /counts': { body: [] },
      'POST /undo': { body: scan },
    })
    render(
      <MemoryRouter initialEntries={['/review/42']}>
        <App />
      </MemoryRouter>,
    )
    await userEvent.click(await screen.findByRole('button', { name: 'Save count' }))
    expect(await screen.findByText(/Count saved/)).toBeInTheDocument()

    await userEvent.click(screen.getByText('Fix a mistake'))
    const answered = screen.getByRole('region', { name: 'Answered Rin Bar' })
    await userEvent.click(within(answered).getByRole('button', { name: 'Undo' }))

    expect(await screen.findByText(/Undone\. The app forgot that photo of Rin Bar\. Save the count again/)).toBeInTheDocument()
    expect(calls.find((c) => c.url.endsWith('/undo'))?.body).toEqual({ item_ids: [1] })
    expect(screen.queryByText(/Your answers/)).not.toBeInTheDocument()
    expect(screen.queryByText(/Count saved/)).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Add this product' })).toHaveLength(2)
  })

  it('undoes every packet of one product together, and keeps the answer if that fails', async () => {
    const named = (id: number) => ({ ...red(id), confirmed_product_id: 7, confirmed_product: rin })
    let tries = 0
    const calls = serve({
      'GET /scans/42': { body: { ...scan, items: [named(1), named(2)] } },
      'POST /undo': () => (tries++ === 0 ? { status: 500 } : { body: scan }),
    })
    render(
      <MemoryRouter initialEntries={['/review/42']}>
        <App />
      </MemoryRouter>,
    )
    await userEvent.click(await screen.findByText('Fix a mistake'))
    await userEvent.click(screen.getByRole('button', { name: 'Undo all 2' }))
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Answered Rin Bar' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Undo all 2' }))
    expect(await screen.findByText(/forgot those 2 photos/)).toBeInTheDocument()
    expect(calls.filter((c) => c.url.endsWith('/undo'))[1].body).toEqual({ item_ids: [1, 2] })
  })

  it('asks again about a packet that was left out by mistake', async () => {
    serve({ 'GET /scans/42': { body: { ...scan, items: [red(1, [vim])] } } })
    render(
      <MemoryRouter initialEntries={['/review/42']}>
        <App />
      </MemoryRouter>,
    )
    await userEvent.click(await screen.findByRole('button', { name: 'No' }))
    expect(screen.queryByText(/Is it Vim Bar/)).not.toBeInTheDocument()
    await userEvent.click(screen.getByText('Fix a mistake'))
    await userEvent.click(screen.getByRole('button', { name: 'Ask again' }))
    expect(screen.getByText(/Is it Vim Bar/)).toBeInTheDocument()
  })

  it('goes back to the shelf without saving', async () => {
    const calls = serve({})
    await openTeach()
    await userEvent.click(screen.getByRole('button', { name: 'Back to the shelf' }))
    expect(screen.getByRole('heading', { name: '2 packets on this shelf' })).toBeInTheDocument()
    expect(confirms(calls)).toHaveLength(0)
  })
})
