import type { ReactNode } from 'react'
import styles from './Surfaces.module.css'

/** The signboard band at the top of a screen: small context line, big head, Hindi line. */
export function ScreenHeader({
  context,
  title,
  hindi,
  children,
}: {
  context?: string
  title: string
  hindi?: string
  children?: ReactNode
}) {
  return (
    <header className={styles.header}>
      {context && <p className={styles.context}>{context}</p>}
      <h1 className={styles.title}>{title}</h1>
      {hindi && (
        <p className={styles.hindi} lang="hi">
          {hindi}
        </p>
      )}
      {children}
    </header>
  )
}

/** A neo-brutalist panel: thick border and hard shadow, for blocks that need action. */
export function Panel({
  children,
  as: Tag = 'section',
  label,
}: {
  children: ReactNode
  as?: 'section' | 'div'
  label?: string
}) {
  return (
    <Tag className={styles.panel} aria-label={label}>
      {children}
    </Tag>
  )
}

/** The carbon-copy order chit (skeuomorphism, used on Orders only). */
export function Slip({
  label,
  children,
  stamp,
}: {
  label: string
  children: ReactNode
  stamp?: string
}) {
  return (
    <section className={styles.slip} aria-label={label}>
      {children}
      {stamp && <span className={styles.stamp}>{stamp}</span>}
    </section>
  )
}

/** Frosted panel for controls over the live camera (glassmorphism, camera only). */
export function Glass({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={[styles.glass, className].filter(Boolean).join(' ')}>{children}</div>
}

/** First-run and empty screens: one soft clay shape, then a plain next step. */
export function EmptyState({
  title,
  body,
  action,
}: {
  title: string
  body: string
  action?: ReactNode
}) {
  return (
    <div className={styles.empty}>
      <div className={styles.clay} aria-hidden="true">
        <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M4 8h3l2-3h6l2 3h3v11H4z" />
          <circle cx="12" cy="13" r="3.5" />
        </svg>
      </div>
      <h2 className={styles.emptyTitle}>{title}</h2>
      <p className={styles.emptyBody}>{body}</p>
      {action}
    </div>
  )
}
