import { Link, Outlet, Route, Routes } from 'react-router-dom'
import { TabBar } from './components/TabBar'
import { EmptyState, ScreenHeader } from './components/Surfaces'
import { Review } from './screens/Review'
import { Scan } from './screens/Scan'
import { Shop } from './screens/Shop'
import { Today } from './screens/Today'
import styles from './App.module.css'

function Layout() {
  return (
    <div className={styles.app}>
      <main className={styles.main}>
        <Outlet />
      </main>
      <TabBar />
    </div>
  )
}

/** Screens still being built say so plainly, with a way back. */
function NotYet({ title }: { title: string }) {
  return (
    <>
      <ScreenHeader title={title} />
      <EmptyState
        title="Coming in the next build"
        body="This screen is designed and is being built now."
        action={<Link to="/">Back to Today</Link>}
      />
    </>
  )
}

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Today />} />
        <Route path="stock" element={<NotYet title="Stock" />} />
        <Route path="orders" element={<NotYet title="Orders" />} />
        <Route path="shop" element={<Shop />} />
        <Route path="*" element={<NotYet title="Not found" />} />
      </Route>
      {/* The camera and its review fill the screen, without the tab bar. */}
      <Route path="scan" element={<Scan />} />
      <Route path="review/:scanId" element={<Review />} />
    </Routes>
  )
}
