import { Outlet } from 'react-router-dom'
import { HeaderNav } from './HeaderNav'

export function AppLayout() {
  return (
    <div className="min-h-dvh">
      <HeaderNav />
      <main className="mx-auto max-w-6xl px-4 py-4 sm:px-6 sm:py-6">
        <Outlet />
      </main>
    </div>
  )
}
