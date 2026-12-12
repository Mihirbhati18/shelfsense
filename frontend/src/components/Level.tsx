import { Icon } from './Icon'
import styles from './Level.module.css'

export type LevelName = 'green' | 'yellow' | 'red'

const LEVELS: Record<LevelName, { label: string; icon: 'check' | 'question' | 'cross' }> = {
  green: { label: 'Sure', icon: 'check' },
  yellow: { label: 'Pick one', icon: 'question' },
  red: { label: 'Retake', icon: 'cross' },
}

/** Recognition level, told apart by shape and word as well as colour. */
export function Level({ level }: { level: LevelName }) {
  const { label, icon } = LEVELS[level]
  return (
    <span className={`${styles.level} ${styles[level]}`}>
      <Icon name={icon} size={16} strokeWidth={3} />
      {label}
    </span>
  )
}
