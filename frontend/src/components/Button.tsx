import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Icon, type IconName } from './Icon'
import styles from './Button.module.css'

export type ButtonTone = 'sign' | 'go' | 'plain' | 'stop'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  tone?: ButtonTone
  icon?: IconName
  wide?: boolean
  children: ReactNode
}

/** The neo-brutalist button: thick border, hard shadow, pressed into its shadow on tap. */
export function Button({
  tone = 'sign',
  icon,
  wide = false,
  className,
  children,
  type = 'button',
  ...rest
}: ButtonProps) {
  const classes = [styles.button, styles[tone], wide && styles.wide, className]
    .filter(Boolean)
    .join(' ')
  return (
    <button type={type} className={classes} {...rest}>
      {icon && <Icon name={icon} size={22} />}
      {children}
    </button>
  )
}
