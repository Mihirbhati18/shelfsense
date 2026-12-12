import type { StockRow } from './api/client'

export const SOON_DAYS = 3

export function whole(n: number) {
  return Math.max(0, Math.round(n))
}

/** One plain line about the product's state, most urgent first. */
export function stockNote(row: StockRow): { text: string; tone: 'stop' | 'muted' | 'plain' } {
  if (row.expected === null) return { text: 'Not counted yet', tone: 'muted' }
  if (row.stale && row.days_since_count !== null)
    return { text: `Counted ${whole(row.days_since_count)} days ago: photograph to check`, tone: 'muted' }
  if (row.days_left !== null && row.days_left <= SOON_DAYS)
    return {
      text: row.days_left < 1 ? 'Runs out today' : `Runs out in about ${whole(row.days_left)} days`,
      tone: 'stop',
    }
  if (row.per_day !== null && row.per_day > 0)
    return { text: `Selling about ${row.per_day.toFixed(1)} a day`, tone: 'plain' }
  return { text: 'No sales seen yet', tone: 'muted' }
}
