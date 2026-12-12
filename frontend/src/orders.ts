import type { OrderLine } from './api/client'

/** Pieces in one pack, read from the server's suggestion (units / packs). */
export function perPack(line: OrderLine): number {
  return line.packs > 0 ? Math.max(1, Math.round(line.units / line.packs)) : 1
}

/**
 * The WhatsApp text for one distributor, built from the packs the shopkeeper
 * settled on (the server's message only knows its own suggestion).
 */
export function orderMessage(
  distributor: string,
  lines: OrderLine[],
  chosen: Record<number, number>,
): string {
  const rows = [`Order for ${distributor}:`]
  for (const line of lines) {
    const count = chosen[line.product.id] ?? line.packs
    if (count <= 0) continue
    const units = count * perPack(line)
    const unit = count === 1 ? 'pack' : 'packs'
    rows.push(`- ${line.product.display_name}: ${count} ${unit} (${units} pcs)`)
  }
  rows.push('Thank you')
  return rows.join('\n')
}

/** Remembers which slips went out today, so the stamp survives a reload. */
export const sentStore = {
  key: (distributor: string, day = new Date().toISOString().slice(0, 10)) =>
    `shelfsense.sent.${day}.${distributor}`,
  has(distributor: string): boolean {
    return localStorage.getItem(this.key(distributor)) !== null
  },
  mark(distributor: string) {
    localStorage.setItem(this.key(distributor), new Date().toISOString())
  },
  clear(distributor: string) {
    localStorage.removeItem(this.key(distributor))
  },
}
