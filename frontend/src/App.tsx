import { Navigate, Route, Routes } from 'react-router-dom'

import ProjectsList from './pages/ProjectsList'
import NewTopic from './pages/NewTopic'
import Workbench from './pages/Workbench'
import MarketPage from './pages/MarketPage'
import StoryPage from './pages/StoryPage'
import BoardPage from './pages/BoardPage'
import AssetsPage from './pages/AssetsPage'
import MediaPage from './pages/MediaPage'
import FinalPage from './pages/FinalPage'
import TimelinePage from './pages/TimelinePage'
import AdminBudget from './pages/admin/AdminBudget'
import AdminRules from './pages/admin/AdminRules'
import AdminEvals from './pages/admin/AdminEvals'
import AdminWorkflow from './pages/admin/AdminWorkflow'
import AdminSkills from './pages/admin/AdminSkills'
import AdminReconcile from './pages/admin/AdminReconcile'
import AdminAudit from './pages/admin/AdminAudit'

/**
 * 13 条路由：用户端 10 条 + 管理端 3 条。
 * 页面之间只换主区内容，外壳（顶栏 / 阶段栏 / 检查栏）统一走 PageShell。
 */
export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/projects" replace />} />

      <Route path="/projects" element={<ProjectsList />} />
      <Route path="/projects/new" element={<NewTopic />} />

      <Route path="/runs/:runNo/workbench" element={<Workbench />} />
      <Route path="/runs/:runNo/market" element={<MarketPage />} />
      <Route path="/runs/:runNo/story" element={<StoryPage />} />
      <Route path="/runs/:runNo/board" element={<BoardPage />} />
      <Route path="/runs/:runNo/assets" element={<AssetsPage />} />
      <Route path="/runs/:runNo/media" element={<MediaPage />} />
      <Route path="/runs/:runNo/final" element={<FinalPage />} />
      <Route path="/runs/:runNo/timeline" element={<TimelinePage />} />

      <Route path="/admin/budget" element={<AdminBudget />} />
      <Route path="/admin/rules" element={<AdminRules />} />
      <Route path="/admin/evals" element={<AdminEvals />} />
      <Route path="/admin/workflow" element={<AdminWorkflow />} />
      <Route path="/admin/skills" element={<AdminSkills />} />
      <Route path="/admin/reconcile" element={<AdminReconcile />} />
      <Route path="/admin/audit" element={<AdminAudit />} />

      <Route path="*" element={<Navigate to="/projects" replace />} />
    </Routes>
  )
}
