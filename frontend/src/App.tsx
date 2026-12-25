import { Link, Outlet, Route, Routes } from 'react-router-dom'
import { TabBar } from './components/TabBar'
import { EmptyState, ScreenHeader } from './components/Surfaces'
import { DistributorEdit, Distributors } from './screens/Distributors'
import { ImportList } from './screens/ImportList'
import { CustomerPage } from './screens/CustomerPage'
import { Orders } from './screens/Orders'
import { PageSettings } from './screens/PageSettings'
import { Review } from './screens/Review'
import { Scan } from './screens/Scan'
import { Shop } from './screens/Shop'
import { Stock } from './screens/Stock'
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
function NotFound() {
  return (
    <>
      <ScreenHeader title="Page not found" />
      <EmptyState
        title="There is no screen here"
        body="The link may be old. Today's orders are one tap away."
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
        <Route path="stock" element={<Stock />} />
        <Route path="orders" element={<Orders />} />
        <Route path="shop" element={<Shop />} />
        <Route path="shop/distributors" element={<Distributors />} />
        <Route path="shop/distributors/:id" element={<DistributorEdit />} />
        <Route path="shop/page" element={<PageSettings />} />
        <Route path="shop/import" element={<ImportList />} />
        <Route path="*" element={<NotFound />} />
      </Route>
      {/* Without the tab bar: the page customers open, the camera and its review. */}
      <Route path="s/:code" element={<CustomerPage />} />
      <Route path="scan" element={<Scan />} />
      <Route path="review/:scanId" element={<Review />} />
    </Routes>
  )
}
