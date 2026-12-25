import type { StockLabel } from './api/client'

/** The only words customers see about stock, in the order they are shown. */
export const LABELS: Record<StockLabel, { text: string; hindi: string }> = {
  available: { text: 'Available', hindi: 'मिल जाएगा' },
  few: { text: 'Few left', hindi: 'थोड़ा बचा है' },
  ask: { text: 'Ask the shop', hindi: 'दुकान से पूछें' },
}
export const LABEL_ORDER: StockLabel[] = ['available', 'few', 'ask']
