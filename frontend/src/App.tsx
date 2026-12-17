import { Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from '@/components/layout/AppLayout'
import { WordsPage } from '@/pages/WordsPage'

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="words" element={<WordsPage />} />
        <Route path="*" element={<Navigate to="/words" replace />} />
      </Route>
    </Routes>
  )
}
