import styles from './Stepper.module.css'

interface StepperProps {
  value: number
  onChange: (value: number) => void
  unit: string // "carton", "box": used in the button names
  min?: number
}

/** Chunky plus and minus for whole packs; one tap per pack, no typing. */
export function Stepper({ value, onChange, unit, min = 0 }: StepperProps) {
  return (
    <div className={styles.stepper}>
      <button
        type="button"
        className={styles.less}
        aria-label={`One ${unit} less`}
        disabled={value <= min}
        onClick={() => onChange(value - 1)}
      >
        −
      </button>
      <output className={styles.value} aria-live="polite">
        {value}
      </output>
      <button
        type="button"
        className={styles.more}
        aria-label={`One ${unit} more`}
        onClick={() => onChange(value + 1)}
      >
        +
      </button>
    </div>
  )
}
