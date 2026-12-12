import { NavLink } from 'react-router-dom'
import { Icon, type IconName } from './Icon'
import styles from './TabBar.module.css'

const TABS: { to: string; label: string; icon: IconName }[] = [
  { to: '/', label: 'Today', icon: 'home' },
  { to: '/stock', label: 'Stock', icon: 'list' },
  { to: '/orders', label: 'Orders', icon: 'receipt' },
  { to: '/shop', label: 'Shop', icon: 'shop' },
]

/** Four tabs with the camera raised in the middle, always one tap away. */
export function TabBar() {
  const [first, second, third, fourth] = TABS
  const tab = ({ to, label, icon }: (typeof TABS)[number]) => (
    <NavLink
      key={to}
      to={to}
      end={to === '/'}
      className={({ isActive }) => (isActive ? `${styles.tab} ${styles.active}` : styles.tab)}
    >
      <Icon name={icon} />
      {label}
    </NavLink>
  )
  return (
    <nav className={styles.bar} aria-label="Main">
      {tab(first)}
      {tab(second)}
      <NavLink to="/scan" className={styles.scan} aria-label="Scan a shelf">
        <Icon name="camera" size={30} />
      </NavLink>
      {tab(third)}
      {tab(fourth)}
    </nav>
  )
}
