import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { Layout } from './components/Layout'
import { WorkspaceProvider } from './hooks/useWorkspace'
import { AIAudit } from './pages/AIAudit'
import { AuditHistory } from './pages/AuditHistory'
import { ChangeExplorer } from './pages/ChangeExplorer'
import { Dashboard } from './pages/Dashboard'
import { ProjectMonitor } from './pages/ProjectMonitor'
import { ReviewCenter } from './pages/ReviewCenter'
import { VerificationCenter } from './pages/VerificationCenter'

export function App() {
  return (
    <BrowserRouter>
      <WorkspaceProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="monitor" element={<ProjectMonitor />} />
            <Route path="changes" element={<ChangeExplorer />} />
            <Route path="verification" element={<VerificationCenter />} />
            <Route path="ai" element={<AIAudit />} />
            <Route path="review" element={<ReviewCenter />} />
            <Route path="history" element={<AuditHistory />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </WorkspaceProvider>
    </BrowserRouter>
  )
}
