const NBSP = ' '

/** Keep a number with its unit so "70 g" never breaks across lines. */
export function keepUnits(text: string): string {
  return text.replace(/(\d) (?=(g|kg|mg|ml|L|pcs|tablets)\b)/g, `$1${NBSP}`)
}

/** "2 cartons", "1 pack": the unit the distributor sells in. */
export function packs(count: number, packType: string): string {
  const word = packType === 'carton' ? 'carton' : packType === 'strip' ? 'strip' : 'pack'
  return `${count}${NBSP}${word}${count === 1 ? '' : 's'}`
}

/** "24 pcs" when packs hold more than one piece; empty when they do not. */
export function pieces(count: number, units: number): string {
  return units > count ? `${units}${NBSP}pcs` : ''
}
