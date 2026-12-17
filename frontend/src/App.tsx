import { Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from '@/components/layout/AppLayout'
import { ProgressPage } from '@/pages/ProgressPage'
import { SessionPage } from '@/pages/SessionPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { SortPage } from '@/pages/SortPage'
import { StudyPage } from '@/pages/StudyPage'
import { TodayPage } from '@/pages/TodayPage'
import { WordsPage } from '@/pages/WordsPage'

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<TodayPage />} />
        <Route path="study" element={<StudyPage />} />
        <Route path="sort" element={<SortPage />} />
        <Route path="words" element={<WordsPage />} />
        <Route path="progress" element={<ProgressPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
      {/* Full screen, so nothing competes with the question. */}
      <Route path="review" element={<SessionPage kind="today" />} />
      <Route path="study/session" element={<SessionPage kind="study" />} />
    </Routes>
  )
}
