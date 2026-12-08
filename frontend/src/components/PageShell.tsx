import { NavLink, useLocation, useParams } from 'react-router-dom'
import type { ReactNode } from 'react'
import { STAGES, TOTAL_GATES, TOTAL_STEPS } from '../lib/constants'

/** 顶栏：所有页面共用，只有右侧徽标随页面变。 */
export function TopBar({ title, right }: { title: string; right?: ReactNode }) {
  return (
    <div className="topbar">
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 'var(--s-3)' }}>
        <span className="t-20">{title}</span>
        <NavLink to="/projects" className="t-12" style={{ textDecoration: 'none' }}>
          全部项目
        </NavLink>
        <NavLink to="/admin/budget" className="t-12" style={{ textDecoration: 'none' }}>
          管理
        </NavLink>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--s-3)' }}>{right}</div>
    </div>
  )
}

/** 左侧阶段栏：四阶段 + 已出的图/片/判据/花费。PRD 要的「哪一步在等你，亮黄灯」。 */
export function StageRail({ active, gates = 0 }: { active?: string; gates?: number }) {
  const { runNo } = useParams()
  const loc = useLocation()
  return (
    <aside className="rail">
      <div className="t-11" style={{ marginBottom: 'var(--s-3)' }}>
        制作阶段 · {TOTAL_STEPS} 环节 / {TOTAL_GATES} 道确认
      </div>
      {STAGES.map((s, i) => {
        const done = STAGES.findIndex((x) => x.key === active) > i
        const on = s.key === active
        return (
          <NavLink
            key={s.key}
            to={runNo ? `/runs/${runNo}/${s.route}` : '/projects'}
            style={{ textDecoration: 'none', color: 'inherit' }}
          >
            <div className="stage">
              <span className={`dot ${on ? 'on' : done ? 'done' : ''}`} />
              <div>
                <div className="t-13" style={{ color: on ? 'var(--text)' : 'var(--text-2)' }}>
                  {i + 1}. {s.label}
                </div>
                <div className="t-11">
                  {s.steps} 环节 · {s.gates} 门{on ? ' · 当前' : ''}
                </div>
              </div>
            </div>
          </NavLink>
        )
      })}
      <div className="meta">
        待确认 {gates} 道
        <br />
        路径：{loc.pathname}
      </div>
    </aside>
  )
}

/** 右检查栏：只在有右栏的页面出现。 */
export function Inspector({ children }: { children: ReactNode }) {
  return <aside style={{ position: 'sticky', top: 'var(--s-5)' }}>{children}</aside>
}

/**
 * 页面外壳：顶栏 + 左阶段栏 + 主区 (+ 右检查栏)。
 * 只有项目列表和后台页去掉右栏，其余一律三栏，页面之间不换骨架。
 */
export function PageShell({
  title,
  active,
  gates,
  right,
  inspector,
  plain,
  children,
}: {
  title: string
  active?: string
  gates?: number
  right?: ReactNode
  inspector?: ReactNode
  plain?: boolean
  children: ReactNode
}) {
  if (plain) {
    // 首页与后台页没有运行上下文，不带阶段栏；其余页面一律三栏
    return (
      <div className="shell">
        <TopBar title={title} right={right} />
        <div style={{ padding: 'var(--s-5) var(--s-6)', minWidth: 0 }}>{children}</div>
      </div>
    )
  }
  return (
    <div className="shell">
      <TopBar title={title} right={right} />
      <div className={`body ${inspector ? '' : 'no-inspect'}`}>
        <StageRail active={active} gates={gates} />
        <main style={{ minWidth: 0 }}>{children}</main>
        {inspector ? <Inspector>{inspector}</Inspector> : null}
      </div>
    </div>
  )
}
