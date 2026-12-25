import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import type { Product, Scan, ScanItem } from '../api/client'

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

const maggi70 = product(1, 'Maggi Masala 70 g')
const maggi140 = product(2, 'Maggi Masala 140 g')
const surf = product(3, 'Surf Excel 1 kg')

const item = (id: number, level: ScanItem['level'], p: Product | null, options: Product[] = []): ScanItem => ({
  id,
  box: { x1: id * 100, y1: 10, x2: id * 100 + 80, y2: 200 },
  level,
  product: p,
  similarity: 0.9,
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
  created_at: '2026-12-12T10:00:00Z',
  items: [
    item(1, 'green', surf),
    item(2, 'green', surf),
    item(3, 'yellow', maggi140, [maggi140, maggi70]),
    item(4, 'red', null),
  ],
  counts: {},
  levels: { green: 2, yellow: 1, red: 1 },
}

function json(body: unknown, ok = true) {
  return Promise.resolve({ ok, status: ok ? 200 : 500, statusText: 'x', json: async () => body })
}

beforeEach(() => {
  localStorage.setItem('shelfsense.shopId', '5')
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:photo' }))
})

describe('Scan without a camera', () => {
  it('offers a photo upload and opens the review', async () => {
    // The upload answers with the scan; the review then loads the same scan.
    const fetch = vi.fn((_url: string, _init?: RequestInit) => json(scan))
    vi.stubGlobal('fetch', fetch)
    render(
      <MemoryRouter initialEntries={['/scan']}>
        <App />
      </MemoryRouter>,
    )
    expect(screen.getByText(/camera is not available here/)).toBeInTheDocument()
    expect(screen.queryByRole('navigation', { name: 'Main' })).not.toBeInTheDocument()
    const photo = new File(['jpeg'], 'shelf.jpg', { type: 'image/jpeg' })
    await userEvent.upload(screen.getByLabelText('Choose a shelf photo'), photo)
    expect(await screen.findByRole('heading', { name: '4 packets on this shelf' })).toBeInTheDocument()
    const [url, init] = fetch.mock.calls[0]
    expect(url).toBe('http://localhost:8000/shops/5/scans')
    expect(init?.body).toBeInstanceOf(FormData)
    expect(screen.getByRole('img', { name: 'The shelf photo' })).toHaveAttribute('src', 'blob:photo')
  })

  it('says when the photo could not be checked', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new TypeError('offline'))))
    render(
      <MemoryRouter initialEntries={['/scan']}>
        <App />
      </MemoryRouter>,
    )
    await userEvent.upload(
      screen.getByLabelText('Choose a shelf photo'),
      new File(['x'], 'shelf.jpg', { type: 'image/jpeg' }),
    )
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be checked')
  })
})

describe('Review', () => {
  function openReview(fetch: ReturnType<typeof vi.fn>) {
    vi.stubGlobal('fetch', fetch)
    render(
      <MemoryRouter initialEntries={['/review/42']}>
        <App />
      </MemoryRouter>,
    )
  }

  it('groups items, confirms the sure ones, takes a pick and saves counts with hidden packets', async () => {
    const calls: Array<{ url: string; body?: string }> = []
    const fetch = vi.fn((url: string, init?: RequestInit) => {
      calls.push({ url, body: init?.body as string | undefined })
      if (url.endsWith('/scans/42')) return json(scan)
      if (url.endsWith('/counts')) return json([])
      return json({})
    })
    openReview(fetch)

    expect(await screen.findByRole('heading', { name: '4 packets on this shelf' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'The shelf photo' })).toHaveAttribute(
      'src',
      'http://localhost:8000/shops/5/scans/42/image',
    )
    const sure = screen.getByRole('region', { name: 'Sure' })
    expect(within(sure).getByText(/^Surf Excel 1\skg$/)).toBeInTheDocument()
    await userEvent.click(within(sure).getByRole('button', { name: 'Confirm all' }))
    expect(await within(sure).findByText('Confirmed')).toBeInTheDocument()
    expect(calls.filter((c) => c.url.includes('/items/1/confirm') || c.url.includes('/items/2/confirm'))).toHaveLength(2)

    const pick = screen.getByRole('region', { name: 'Pick the right one' })
    await userEvent.click(within(pick).getByRole('button', { name: /Maggi Masala 70\sg/ }))
    expect(screen.queryByRole('region', { name: 'Pick the right one' })).not.toBeInTheDocument()
    const pickCall = calls.find((c) => c.url.includes('/items/3/confirm'))
    expect(JSON.parse(pickCall!.body!)).toEqual({ product_id: 1 })

    expect(screen.getByRole('region', { name: 'Not taught yet' })).toHaveTextContent('1')
    expect(screen.getByRole('link', { name: 'Retake' })).toHaveAttribute('href', '/scan')

    const hidden = screen.getByRole('region', { name: 'Packets the photo cannot see' })
    expect(within(hidden).getByText('2 seen, 2 in total')).toBeInTheDocument()
    const surfRow = within(hidden).getByText(/^Surf Excel 1\skg$/).closest('li')!
    await userEvent.click(within(surfRow).getByRole('button', { name: 'One hidden packet more' }))
    await userEvent.click(within(surfRow).getByRole('button', { name: 'One hidden packet more' }))
    expect(within(hidden).getByText('2 seen, 4 in total')).toBeInTheDocument()
    await userEvent.click(within(hidden).getByRole('button', { name: 'Save count' }))
    expect(await within(hidden).findByText(/Count saved/)).toBeInTheDocument()
    const counts = calls.find((c) => c.url.endsWith('/scans/42/counts'))
    expect(JSON.parse(counts!.body!)).toEqual({ hidden: { '3': 2 }, skip: [] })
  })

  it('leaves out an item that is none of the suggestions', async () => {
    openReview(vi.fn((url: string) => (url.endsWith('/scans/42') ? json(scan) : json({}))))
    const pick = await screen.findByRole('region', { name: 'Pick the right one' })
    const hidden = screen.getByRole('region', { name: 'Packets the photo cannot see' })
    expect(within(hidden).getByText(/^Maggi Masala 140\sg$/)).toBeInTheDocument()
    await userEvent.click(within(pick).getByRole('button', { name: 'None of these' }))
    expect(screen.queryByRole('region', { name: 'Pick the right one' })).not.toBeInTheDocument()
    expect(within(hidden).queryByText(/Maggi/)).not.toBeInTheDocument()
  })

  it('asks about a not-taught item with a guess, and counts it only after Yes', async () => {
    const guessed: Scan = {
      ...scan,
      items: [item(1, 'green', surf), item(5, 'red', null, [maggi70]), item(6, 'red', null, [maggi140])],
    }
    const calls: string[] = []
    openReview(
      vi.fn((url: string) => {
        calls.push(url)
        return url.endsWith('/scans/42') ? json(guessed) : json({})
      }),
    )
    const red = await screen.findByRole('region', { name: 'Not taught yet' })
    const hidden = screen.getByRole('region', { name: 'Packets the photo cannot see' })
    expect(within(hidden).queryByText(/Maggi/)).not.toBeInTheDocument() // red is never counted as a guess
    expect(within(red).getByText(/Is it Maggi Masala 70\sg\?/)).toBeInTheDocument()

    const [yes] = within(red).getAllByRole('button', { name: 'Yes' })
    await userEvent.click(yes)
    expect(calls.some((u) => u.includes('/items/5/confirm'))).toBe(true)
    expect(within(hidden).getByText(/^Maggi Masala 70\sg$/)).toBeInTheDocument()

    await userEvent.click(within(red).getByRole('button', { name: 'No' }))
    expect(within(red).queryByText(/Is it/)).not.toBeInTheDocument()
    expect(within(hidden).queryByText(/140/)).not.toBeInTheDocument()
  })

  it('offers every product an unsure label may be', async () => {
    const unsure: Scan = { ...scan, items: [item(5, 'red', null, [maggi70, maggi140])] }
    const bodies: string[] = []
    openReview(
      vi.fn((url: string, init?: RequestInit) => {
        if (url.endsWith('/confirm')) bodies.push(init!.body as string)
        return url.endsWith('/scans/42') ? json(unsure) : json({})
      }),
    )
    const red = await screen.findByRole('region', { name: 'Not taught yet' })
    expect(within(red).getByText('Is it one of these?')).toBeInTheDocument()
    await userEvent.click(within(red).getByRole('button', { name: /Maggi Masala 140/ }))
    expect(JSON.parse(bodies[0])).toEqual({ product_id: 2 })
  })

  it('asks about three not-taught items at a time', async () => {
    const many: Scan = {
      ...scan,
      items: [1, 2, 3, 4, 5].map((n) => item(n, 'red', null, [maggi70])),
    }
    openReview(vi.fn(() => json(many)))
    const red = await screen.findByRole('region', { name: 'Not taught yet' })
    expect(within(red).getAllByText(/Is it/)).toHaveLength(3)
    await userEvent.click(within(red).getByRole('button', { name: 'Show 2 more' }))
    expect(within(red).getAllByText(/Is it/)).toHaveLength(5)
  })

  it('reports a failed confirm without losing the screen', async () => {
    const fetch = vi.fn((url: string) => (url.endsWith('/scans/42') ? json(scan) : json({}, false)))
    openReview(fetch)
    const sure = await screen.findByRole('region', { name: 'Sure' })
    await userEvent.click(within(sure).getByRole('button', { name: 'Confirm all' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('did not save')
    expect(within(sure).getByRole('button', { name: 'Confirm all' })).toBeEnabled()
  })

  it('says when the scan cannot be opened', async () => {
    openReview(vi.fn(() => json({}, false)))
    expect(await screen.findByRole('heading', { name: 'This scan could not be opened' })).toBeInTheDocument()
  })
})
