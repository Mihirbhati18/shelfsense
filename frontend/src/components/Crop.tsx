import type { Scan, ScanItem } from '../api/client'
import styles from './Crop.module.css'

/** One packet cut out of the shelf photo, without a second download. */
export function Crop({ photo, scan, item }: { photo: string; scan: Scan; item: ScanItem }) {
  const { x1, y1, x2, y2 } = item.box
  const w = Math.max(1, x2 - x1)
  const h = Math.max(1, y2 - y1)
  const pos = (start: number, size: number, total: number) =>
    total - size > 0 ? `${(start / (total - size)) * 100}%` : '0%'
  return (
    <div
      className={styles.crop}
      role="img"
      aria-label="Close-up of the packet"
      style={{
        aspectRatio: `${w} / ${h}`,
        backgroundImage: `url(${photo})`,
        backgroundSize: `${(scan.width / w) * 100}% ${(scan.height / h) * 100}%`,
        backgroundPosition: `${pos(x1, w, scan.width)} ${pos(y1, h, scan.height)}`,
      }}
    />
  )
}
