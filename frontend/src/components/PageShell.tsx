import type { ReactNode } from 'react'
import Sidebar from './Sidebar'
import { STAGES, TOTAL_GATES, TOTAL_STEPS } from '../lib/constants'

/** 页面标题区：小标签 + 大标题 + 副标题 + 右侧动作。所有页面同一套。 */
export function PageHead({
  eyebrow,
  title,
  sub,
  actions,
}: {
  eyebrow?: string
  title: string
  sub?: string
  actions?: ReactNode
}) {
  return (
    <div className="pagehead">
      <div>
        {eyebrow ? <div className="cap">{eyebrow}</div> : null}
        <div className="t-26">{title}</div>
        {sub ? <div className="sub">{sub}</div> : null}
      </div>
      {actions ? <div className="actions">{actions}</div> : null}
    </div>
  )
}

/** 右检查栏 */
export function Inspector({ children }: { children: ReactNode }) {
  return <aside style={{ position: 'sticky', top: 'var(--s-5)' }}>{children}</aside>
}

/** 运行页的四阶段栏（配合主区与检查栏，构成三栏） */
export function StageRail({ active }: { active?: string }) {
  const idx = STAGES.findIndex((s) => s.key === active)
  return (
    <div className="rail">
      <div className="t-11" style={{ marginBottom: 'var(--s-3)' }}>
        {TOTAL_STEPS} 环节 · {TOTAL_GATES} 道确认
      </div>
      {STAGES.map((s, i) => (
        <div key={s.key} className="stage">
          <span className={`dot ${s.key === active ? 'on' : idx > i ? 'done' : ''}`} />
          <div>
            <div className="t-13" style={{ color: s.key === active ? 'var(--text)' : 'var(--text-2)' }}>
              {s.label}
            </div>
            <div className="t-11">{s.steps} 环节 · {s.gates} 门</div>
          </div>
        </div>
      ))}
      <div className="meta">当前阶段：{STAGES.find((s) => s.key === active)?.label ?? '—'}</div>
    </div>
  )
}

/**
 * 页面外壳：左侧导航 + 主区（标题区 + 内容）。
 * 运行内的页面额外加「四阶段栏 + 右检查栏」，不换骨架、不换主题。
 */
export default function PageShell({
  title,
  eyebrow,
  sub,
  active,
  right,
  inspector,
  children,
}: {
  title: string
  eyebrow?: string
  sub?: string
  active?: string
  right?: ReactNode
  inspector?: ReactNode
  children: ReactNode
}) {
  const inRun = Boolean(active)
  return (
    <div className="app">
      <Sidebar active={active} />
      <main className="main">
        <PageHead eyebrow={eyebrow} title={title} sub={sub} actions={right} />
        {inRun ? (
          <div className={`body ${inspector ? '' : 'no-inspect'}`}>
            <StageRail active={active} />
            <div style={{ minWidth: 0 }}>{children}</div>
            {inspector ? <Inspector>{inspector}</Inspector> : null}
          </div>
        ) : (
          children
        )}
      </main>
    </div>
  )
}
