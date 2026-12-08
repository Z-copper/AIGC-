import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import PageShell from '../components/PageShell'
import { TOTAL_GATES, TOTAL_STEPS } from '../lib/constants'

type Project = {
  id: number
  name: string
  topic: string
  eps: number
  done: number
  status: '制作中' | '已完成' | '草稿'
  spent: number
  cap: number
  shots: number
  score: number
  updated: string
}

const PROJECTS: Project[] = [
  { id: 1, name: '深夜便利店', topic: '都市奇幻 · 悬疑', eps: 12, done: 3, status: '制作中', spent: 246, cap: 600, shots: 15, score: 78, updated: '12-08' },
  { id: 2, name: '最后一个快递', topic: '都市奇谈 · 温情', eps: 8, done: 8, status: '已完成', spent: 588, cap: 600, shots: 12, score: 84, updated: '12-06' },
  { id: 3, name: '镜中人', topic: '校园怪谈 · 恐怖', eps: 6, done: 0, status: '草稿', spent: 0, cap: 400, shots: 0, score: 0, updated: '12-05' },
]

const TABS: Array<{ key: 'ALL' | Project['status']; label: string }> = [
  { key: 'ALL', label: '全部' },
  { key: '制作中', label: '制作中' },
  { key: '已完成', label: '已完成' },
  { key: '草稿', label: '草稿' },
]

const BADGE: Record<Project['status'], string> = {
  已完成: 'ok',
  制作中: 'warn',
  草稿: 'mute',
}

export default function ProjectsList() {
  const nav = useNavigate()
  const [tab, setTab] = useState<'ALL' | Project['status']>('ALL')

  const counts = useMemo(
    () => ({
      ALL: PROJECTS.length,
      制作中: PROJECTS.filter((p) => p.status === '制作中').length,
      已完成: PROJECTS.filter((p) => p.status === '已完成').length,
      草稿: PROJECTS.filter((p) => p.status === '草稿').length,
    }),
    [],
  )

  const list = tab === 'ALL' ? PROJECTS : PROJECTS.filter((p) => p.status === tab)

  return (
    <PageShell
      eyebrow="FILMOGRAPHY · 项目库"
      title="我的项目"
      sub={`管理和追踪你的 AI 漫剧创作 · 每集 ${TOTAL_STEPS} 环节 / ${TOTAL_GATES} 道人工确认`}
      right={
        <>
          <Link to="/admin/evals" className="btn sm">评测与对账</Link>
          <button className="btn primary" onClick={() => nav('/projects/new')}>＋ 新建创作</button>
        </>
      }
    >
      <div className="filterbar">
        <span className="cap">FILTER</span>
        {TABS.map((t) => (
          <button
            key={t.key}
            className={`ftab ${tab === t.key ? 'on' : ''}`}
            onClick={() => setTab(t.key)}
          >
            {t.label}
            <span className="n">{String(counts[t.key]).padStart(2, '0')}</span>
          </button>
        ))}
      </div>

      <div className="cardgrid">
        {list.map((p) => (
          <div key={p.id} className="card" style={{ padding: 'var(--s-3)', cursor: 'pointer' }}>
            <Link to={`/runs/R-DEMO-${p.id}/workbench`} style={{ textDecoration: 'none', color: 'inherit' }}>
              <div className="cover">
                <div className="ph">{p.shots ? `第 1 集首帧` : '尚未出片'}</div>
                <span className={`badge ${BADGE[p.status]}`}>{p.status}</span>
                <span className="shots">{p.shots} 镜</span>
                {p.status === '制作中' ? <div className="play">Live Preview</div> : null}
              </div>

              <div style={{ padding: 'var(--s-3) var(--s-2) 0' }}>
                <div className="t-16" style={{ lineHeight: 1.35 }}>{p.name}</div>
                <div className="t-11" style={{ marginTop: 2 }}>
                  S {String(p.id).padStart(3, '0')} · {p.updated} · {p.topic}
                </div>

                <div className="bar" style={{ marginTop: 'var(--s-3)' }}>
                  <i style={{ width: `${Math.round((p.done / p.eps) * 100)}%` }} />
                </div>

                <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginTop: 'var(--s-2)' }}>
                  <span className="t-11">
                    已出 {p.done}/{p.eps} 集 · 花费 {p.spent}/{p.cap}
                  </span>
                  <span className="score">{p.score ? `SCORE ${p.score}/100` : 'SCORE —'}</span>
                </div>
              </div>
            </Link>
          </div>
        ))}

        <div
          className="card"
          style={{
            borderStyle: 'dashed',
            display: 'grid',
            placeItems: 'center',
            minHeight: 268,
            color: 'var(--text-3)',
            cursor: 'pointer',
          }}
          onClick={() => nav('/projects/new')}
        >
          <div style={{ textAlign: 'center' }}>
            <div className="t-20" style={{ color: 'var(--accent)' }}>＋</div>
            <div className="t-12">新建创作</div>
          </div>
        </div>
      </div>
    </PageShell>
  )
}
