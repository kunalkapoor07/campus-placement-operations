import { Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { DriveDetailPage } from './pages/DriveDetail'
import { DrivesPage } from './pages/Drives'
import { ImportsPage } from './pages/Imports'
import { NotFoundPage } from './pages/NotFound'
import { OverviewPage } from './pages/Overview'
import { ReportsPage } from './pages/Reports'
import { SignInPage } from './pages/SignIn'
import { VerificationPage } from './pages/Verification'

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<OverviewPage />} />
        <Route path="verification" element={<VerificationPage />} />
        <Route path="drives" element={<DrivesPage />} />
        <Route path="drives/:code" element={<DriveDetailPage />} />
        <Route path="imports" element={<ImportsPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="sign-in" element={<SignInPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
