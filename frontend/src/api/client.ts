/** Typed client for the ShelfSense API (backend/src/shelfsense/api). */

const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? 'http://localhost:8000'
const SHOP_KEY = 'shelfsense.shopId'

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE}${path}`, init)
  } catch {
    throw new ApiError(0, 'Cannot reach the ShelfSense server.')
  }
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      /* not JSON: keep the status text */
    }
    throw new ApiError(response.status, detail)
  }
  return response.json() as Promise<T>
}

export interface Product {
  id: number
  barcode: string | null
  brand: string
  product: string
  variant: string | null
  size: string | null
  display_name: string
  pack_type: string
  units_per_pack: number
}

export interface NewProduct {
  brand: string
  product: string
  size: string | null
  barcode: string | null
}

export interface Shop {
  id: number
  name: string
  created_at: string
}

export interface Setup {
  products: number
  starter: number
  starter_loaded: boolean
  distributors: number
  without_distributor: number
}

export interface Supplied {
  product: Product
  pack_size: number
}

export interface Distributor {
  id: number
  name: string
  lead_days: number
  products: Supplied[]
}

export interface ShopImport {
  saved: boolean
  new_products: number
  known_products: number
  with_stock: number
  examples: { name: string; stock: number | null }[]
  problem_count: number
  problems: { row: number; message: string }[]
}

export type StockLabel = 'available' | 'few' | 'ask'

export interface ShopPage {
  open: boolean
  code: string | null
  whatsapp: string | null
  products: { product: Product; label: StockLabel; hidden: boolean }[]
}

export interface PublicPage {
  shop: string
  whatsapp: string | null
  checked_days_ago: number | null
  items: { name: string; label: StockLabel }[]
}

export interface OrderLine {
  product: Product
  urgency: 'order' | 'check'
  packs: number
  units: number
  days_left: number
  reason: string
}

export interface DistributorOrder {
  distributor: string
  lines: OrderLine[]
  message: string
}

export interface Reorder {
  orders: DistributorOrder[]
  not_moving: Product[]
}

export interface StockRow {
  product: Product
  expected: number | null
  low: number | null
  high: number | null
  per_day: number | null
  rate_source: string | null
  days_left: number | null
  last_count: number | null
  days_since_count: number | null
  stale: boolean
  anomalies: string[]
}

export type LevelName = 'green' | 'yellow' | 'red'

export interface ScanItem {
  id: number
  box: { x1: number; y1: number; x2: number; y2: number }
  level: LevelName
  product: Product | null
  similarity: number
  options: Product[]
  reasons: string[]
  confirmed_product_id: number | null
  confirmed_product: Product | null
}

export interface Scan {
  id: number
  shop_id: number
  width: number
  height: number
  duration_ms: number
  created_at: string
  items: ScanItem[]
  counts: Record<string, number>
  levels: Partial<Record<LevelName, number>>
}

export interface StockEvent {
  id: number
  product_id: number
  kind: string
  quantity: number
  at: string
  source: string
}

export const shopStore = {
  get(): number | null {
    const raw = localStorage.getItem(SHOP_KEY)
    return raw ? Number(raw) : null
  },
  set(id: number) {
    localStorage.setItem(SHOP_KEY, String(id))
  },
}

const send = (method: 'POST' | 'PUT', body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  createShop: (name: string) =>
    request<Shop>('/shops', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    }),
  getShop: (id: number) => request<Shop>(`/shops/${id}`),
  getSetup: (shopId: number) => request<Setup>(`/shops/${shopId}/setup`),
  loadStarter: () => request<{ added: number }>('/products/starter', { method: 'POST' }),
  getDistributors: (shopId: number) => request<Distributor[]>(`/shops/${shopId}/distributors`),
  addDistributor: (shopId: number, name: string, leadDays: number) =>
    request<Distributor>(`/shops/${shopId}/distributors`, send('POST', { name, lead_days: leadDays })),
  changeDistributor: (shopId: number, id: number, name: string, leadDays: number) =>
    request<Distributor>(
      `/shops/${shopId}/distributors/${id}`,
      send('PUT', { name, lead_days: leadDays }),
    ),
  setSupplied: (shopId: number, id: number, products: Supplied[]) =>
    request<Distributor>(
      `/shops/${shopId}/distributors/${id}/products`,
      send(
        'PUT',
        products.map((s) => ({ product_id: s.product.id, pack_size: s.pack_size })),
      ),
    ),
  removeDistributor: (shopId: number, id: number) =>
    request<Distributor>(`/shops/${shopId}/distributors/${id}`, { method: 'DELETE' }),
  importList: (shopId: number, file: Blob, save: boolean) => {
    const form = new FormData()
    form.append('file', file, 'list.csv')
    return request<ShopImport>(`/shops/${shopId}/import?save=${save}`, { method: 'POST', body: form })
  },
  getPage: (shopId: number) => request<ShopPage>(`/shops/${shopId}/page`),
  changePage: (
    shopId: number,
    page: { open: boolean; whatsapp: string | null; hidden: number[] },
  ) => request<ShopPage>(`/shops/${shopId}/page`, send('PUT', page)),
  newPageLink: (shopId: number) =>
    request<ShopPage>(`/shops/${shopId}/page/new-link`, { method: 'POST' }),
  getPublicPage: (code: string) => request<PublicPage>(`/public/${encodeURIComponent(code)}`),
  getReorder: (shopId: number) => request<Reorder>(`/shops/${shopId}/reorder`),
  getStock: (shopId: number) => request<StockRow[]>(`/shops/${shopId}/stock`),
  recordDelivery: (shopId: number, productId: number, units: number) =>
    request<StockEvent>(`/shops/${shopId}/stock/events`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product_id: productId, kind: 'stock_in', quantity: units }),
    }),
  createScan: (shopId: number, photo: Blob) => {
    const form = new FormData()
    form.append('image', photo, 'shelf.jpg')
    return request<Scan>(`/shops/${shopId}/scans`, { method: 'POST', body: form })
  },
  getScan: (shopId: number, scanId: number) => request<Scan>(`/shops/${shopId}/scans/${scanId}`),
  scanImageUrl: (shopId: number, scanId: number) =>
    `${BASE}/shops/${shopId}/scans/${scanId}/image`,
  confirmItem: (shopId: number, scanId: number, itemId: number, productId: number, barcode?: string) =>
    request<ScanItem>(`/shops/${shopId}/scans/${scanId}/items/${itemId}/confirm`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product_id: productId, barcode }),
    }),
  saveCounts: (shopId: number, scanId: number, hidden: Record<number, number>, skip: number[]) =>
    request<StockEvent[]>(`/shops/${shopId}/scans/${scanId}/counts`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ hidden, skip }),
    }),
  recheckScan: (shopId: number, scanId: number) =>
    request<Scan>(`/shops/${shopId}/scans/${scanId}/recheck`, { method: 'POST' }),
  undoAnswers: (shopId: number, scanId: number, itemIds: number[]) =>
    request<Scan>(`/shops/${shopId}/scans/${scanId}/undo`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ item_ids: itemIds }),
    }),
  readBarcode: (photo: Blob) => {
    const form = new FormData()
    form.append('image', photo, 'barcode.jpg')
    return request<{ barcode: string }>('/barcodes/read', { method: 'POST', body: form })
  },
  productByBarcode: (code: string) => request<Product>(`/products/barcode/${code}`),
  searchProducts: (query: string, limit: number) =>
    request<{ product: Product }[]>(`/products?q=${encodeURIComponent(query)}&limit=${limit}`),
  createProduct: (product: NewProduct) =>
    request<Product>('/products', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(product),
    }),
}

/** A WhatsApp link that opens the chat picker with the order text filled in. */
export function whatsappLink(message: string, number = ''): string {
  return `https://wa.me/${number}?text=${encodeURIComponent(message)}`
}
