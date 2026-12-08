import { NavLink, useParams } from 'react-router-dom'
import { STAGES } from '../lib/constants'

/** 左侧导航：全局入口 + （在运行内时）四阶段进度。基准是青枫那套「图标导航 + 金色选中」。 */
export default function Sidebar({ active }: { active?: string }) {
  const { runNo } = useParams()

  const stageIndex = STAGES.findIndex((s) => s.key === active)

  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="mark">漫</span>
        <span className="name">
          漫剧 <span>STUDIO</span>
        </span>
      </div>

      <div className="navgroup">
        <div className="cap">创作</div>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/projects" end>
          <span className="ico">▤</span>我的项目
        </NavLink>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/projects/new">
          <span className="ico">＋</span>新建创作
        </NavLink>
        <NavLink
          className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`}
          to={runNo ? `/runs/${runNo}/workbench` : '/projects'}
        >
          <span className="ico">✎</span>创作工坊
        </NavLink>
      </div>

      {runNo ? (
        <div className="navgroup">
          <div className="cap">本运行 · 四阶段</div>
          {STAGES.map((s, i) => {
            const on = s.key === active
            const done = stageIndex > i
            return (
              <NavLink
                key={s.key}
                className={`navitem ${on ? 'on' : ''}`}
                to={`/runs/${runNo}/${s.route}`}
                style={{ color: on ? 'var(--accent)' : done ? 'var(--text-2)' : undefined }}
              >
                <span className="ico">{done ? '✓' : i + 1}</span>
                {s.label}
                <span className="tail">{s.gates} 门</span>
              </NavLink>
            )
          })}
        </div>
      ) : null}

      <div className="navgroup">
        <div className="cap">维护</div>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/admin/budget">
          <span className="ico">◫</span>预算与额度
        </NavLink>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/admin/rules">
          <span className="ico">◎</span>规则与判据
        </NavLink>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/admin/evals">
          <span className="ico">◇</span>评测与对账
        </NavLink>
      </div>
    </aside>
  )
}
