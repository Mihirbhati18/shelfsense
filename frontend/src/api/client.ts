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

export interface Shop {
  id: number
  name: string
  created_at: string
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

export const shopStore = {
  get(): number | null {
    const raw = localStorage.getItem(SHOP_KEY)
    return raw ? Number(raw) : null
  },
  set(id: number) {
    localStorage.setItem(SHOP_KEY, String(id))
  },
}

export const api = {
  createShop: (name: string) =>
    request<Shop>('/shops', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    }),
  getShop: (id: number) => request<Shop>(`/shops/${id}`),
  getReorder: (shopId: number) => request<Reorder>(`/shops/${shopId}/reorder`),
}

/** A WhatsApp link that opens the chat picker with the order text filled in. */
export function whatsappLink(message: string): string {
  return `https://wa.me/?text=${encodeURIComponent(message)}`
}
