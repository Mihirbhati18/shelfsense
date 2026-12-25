import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import App from './App'
import type { Reorder } from './api/client'
import { Stepper } from './components/Stepper'

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

function mockFetch(...responses: Array<{ ok: boolean; status?: number; body?: unknown } | Error>) {
  const fn = vi.fn()
  for (const r of responses) {
    if (r instanceof Error) fn.mockRejectedValueOnce(r)
    else
      fn.mockResolvedValueOnce({
        ok: r.ok,
        status: r.status ?? (r.ok ? 200 : 500),
        statusText: 'x',
        json: async () => r.body,
      })
  }
  vi.stubGlobal('fetch', fn)
  return fn
}

const product = (id: number, name: string, pack = 'carton') => ({
  id,
  barcode: null,
  brand: name.split(' ')[0],
  product: name,
  variant: null,
  size: null,
  display_name: name,
  pack_type: pack,
  units_per_pack: 48,
})

const reorder: Reorder = {
  orders: [
    {
      distributor: 'Sharma Traders',
      lines: [
        { product: product(1, 'Maggi Masala 70 g'), urgency: 'order', packs: 2, units: 96, days_left: 1.6, reason: '' },
        { product: product(2, 'Tata Salt 1 kg', 'single'), urgency: 'check', packs: 1, units: 1, days_left: 2, reason: 'may be low' },
      ],
      message: 'Order for Sharma Traders:\n- Maggi Masala 70 g: 2 packs (96 pcs)\nThank you',
    },
  ],
  not_moving: [product(3, 'Horlicks 1 kg', 'single')],
}

describe('tab bar', () => {
  it('has four tabs and a raised scan button', () => {
    localStorage.setItem('shelfsense.shopId', '1')
    mockFetch({ ok: true, body: { orders: [], not_moving: [] } })
    renderAt('/')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    const links = within(nav).getAllByRole('link')
    expect(links.map((l) => l.textContent || l.getAttribute('aria-label'))).toEqual([
      'Today',
      'Stock',
      'Scan a shelf',
      'Orders',
      'Shop',
    ])
    expect(within(nav).getByRole('link', { name: 'Today' })).toHaveAttribute('aria-current', 'page')
  })
})

describe('Today', () => {
  it('asks for shop setup when no shop is saved', () => {
    renderAt('/')
    expect(screen.getByRole('heading', { name: 'Set up your shop first' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Set up shop' })).toHaveAttribute('href', '/shop')
  })

  it('shows the order list from the API with a WhatsApp link', async () => {
    localStorage.setItem('shelfsense.shopId', '7')
    const fetch = mockFetch({ ok: true, body: reorder })
    renderAt('/')
    expect(await screen.findByRole('heading', { name: '1 thing to order today' })).toBeInTheDocument()
    expect(fetch).toHaveBeenCalledWith('http://localhost:8000/shops/7/reorder', undefined)
    const order = screen.getByRole('region', { name: 'Order for Sharma Traders' })
    expect(within(order).getByText(/^Maggi Masala 70\sg$/)).toBeInTheDocument()
    expect(within(order).getByText(/^2\scartons$/)).toBeInTheDocument()
    expect(within(order).getByText(/^96\spcs$/)).toBeInTheDocument()
    const send = within(order).getByRole('link', { name: 'Send order on WhatsApp' })
    expect(send.getAttribute('href')).toContain('https://wa.me/?text=Order%20for%20Sharma%20Traders')
    expect(screen.getByRole('link', { name: /Check Tata Salt 1\skg/ })).toBeInTheDocument()
    expect(screen.getByText(/Horlicks 1 kg/)).toBeInTheDocument()
  })

  it('shows an empty state when nothing needs ordering', async () => {
    localStorage.setItem('shelfsense.shopId', '7')
    mockFetch({ ok: true, body: { orders: [], not_moving: [] } })
    renderAt('/')
    expect(await screen.findByRole('heading', { name: 'Nothing to order today' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Photograph a shelf' })).toHaveAttribute('href', '/scan')
  })

  it('explains a failed connection and retries', async () => {
    localStorage.setItem('shelfsense.shopId', '7')
    mockFetch(new TypeError('offline'), { ok: true, body: reorder })
    renderAt('/')
    expect(await screen.findByRole('alert')).toHaveTextContent('server is not answering')
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: '1 thing to order today' })).toBeInTheDocument()
  })

  it('explains a server error', async () => {
    localStorage.setItem('shelfsense.shopId', '7')
    mockFetch({ ok: false, status: 500, body: { detail: 'boom' } })
    renderAt('/')
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded')
  })
})

describe('Shop setup', () => {
  it('requires a name, saves the shop and shows what to set up', async () => {
    mockFetch(
      { ok: true, body: { id: 3, name: 'Ramesh Kirana', created_at: '' } },
      { ok: true, body: { id: 3, name: 'Ramesh Kirana', created_at: '' } },
      {
        ok: true,
        body: { products: 0, starter: 519, starter_loaded: false, distributors: 0, without_distributor: 0 },
      },
    )
    renderAt('/shop')
    await userEvent.click(screen.getByRole('button', { name: 'Save shop' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Type your shop name')
    await userEvent.type(screen.getByLabelText('Shop name'), 'Ramesh Kirana')
    await userEvent.click(screen.getByRole('button', { name: 'Save shop' }))
    expect(await screen.findByRole('button', { name: 'Load products' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Ramesh Kirana' })).toBeInTheDocument()
    expect(localStorage.getItem('shelfsense.shopId')).toBe('3')
  })

  it('reports a failed save', async () => {
    mockFetch(new TypeError('offline'))
    renderAt('/shop')
    await userEvent.type(screen.getByLabelText('Shop name'), 'Ramesh Kirana')
    await userEvent.click(screen.getByRole('button', { name: 'Save shop' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be saved')
  })
})

describe('Stepper', () => {
  it('changes by one pack and stops at the minimum', async () => {
    const onChange = vi.fn()
    const { rerender } = render(<Stepper value={1} onChange={onChange} unit="carton" />)
    await userEvent.click(screen.getByRole('button', { name: 'One carton more' }))
    expect(onChange).toHaveBeenLastCalledWith(2)
    await userEvent.click(screen.getByRole('button', { name: 'One carton less' }))
    expect(onChange).toHaveBeenLastCalledWith(0)
    rerender(<Stepper value={0} onChange={onChange} unit="carton" />)
    expect(screen.getByRole('button', { name: 'One carton less' })).toBeDisabled()
  })
})

describe('unknown pages', () => {
  it('say so and link back', () => {
    renderAt('/no-such-screen')
    expect(screen.getByRole('heading', { name: 'There is no screen here' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to Today' })).toHaveAttribute('href', '/')
  })
})

describe('format', () => {
  it('keeps numbers with units and counts pieces', async () => {
    const { keepUnits, packs, pieces } = await import('./format')
    expect(keepUnits('Parle-G 70 g and Oil 1 L')).toBe('Parle-G 70\u00a0g and Oil 1\u00a0L')
    expect(keepUnits('Rack 2 top')).toBe('Rack 2 top')
    expect(packs(1, 'single')).toBe('1\u00a0pack')
    expect(packs(3, 'strip')).toBe('3\u00a0strips')
    expect(pieces(2, 24)).toBe('24\u00a0pcs')
    expect(pieces(2, 2)).toBe('')
  })
})
