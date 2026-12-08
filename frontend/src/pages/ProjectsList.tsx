import { Link } from 'react-router-dom'
import { PageShell } from '../components/PageShell'
import { TOTAL_GATES, TOTAL_STEPS } from '../lib/constants'

const PROJECTS = [
  { id: 1, name: '深夜便利店', topic: '都市奇幻 · 悬疑', eps: 12, done: 3, status: '制作中', spent: 246, cap: 600, shots: 15, score: 78 },
  { id: 2, name: '最后一个快递', topic: '都市奇谈 · 温情', eps: 8, done: 8, status: '已完成', spent: 588, cap: 600, shots: 12, score: 84 },
  { id: 3, name: '镜中人', topic: '校园怪谈 · 恐怖', eps: 6, done: 0, status: '草稿', spent: 0, cap: 400, shots: 0, score: 0 },
]

export default function ProjectsList() {
  return (
    <PageShell
      title="项目"
      plain
      right={
        <Link to="/projects/new">
          <button className="btn primary">新建选题</button>
        </Link>
      }
    >
      <div style={{ display: 'flex', gap: 'var(--s-3)', marginBottom: 'var(--s-5)' }}>
        <span className="chip mute">全部 3</span>
        <span className="chip info">制作中 1</span>
        <span className="chip ok">已完成 1</span>
        <span className="chip mute">草稿 1</span>
        <span className="t-11" style={{ marginLeft: 'auto', alignSelf: 'center' }}>
          每集 {TOTAL_STEPS} 环节 / {TOTAL_GATES} 道确认
        </span>
      </div>

      <div style={{ display: 'grid', gap: 'var(--s-3)' }}>
        {PROJECTS.map((p) => (
          <Link
            key={p.id}
            to={`/runs/R-DEMO-${p.id}/workbench`}
            style={{ textDecoration: 'none', color: 'inherit' }}
          >
            <div className="card" style={{ display: 'grid', gridTemplateColumns: '88px minmax(0,1fr) 180px 140px', gap: 'var(--s-4)', alignItems: 'center' }}>
              <div style={{ height: 64, borderRadius: 'var(--r-md)', background: 'var(--surface-3)', display: 'grid', placeItems: 'center' }}>
                <span className="t-16" style={{ color: 'var(--text-3)' }}>{p.name.slice(0, 1)}</span>
              </div>

              <div>
                <div className="t-16">{p.name}</div>
                <div className="t-12">{p.topic} · {p.eps} 集 {p.shots ? `· ${p.shots} 镜/集` : ''}</div>
                <div className="bar" style={{ marginTop: 'var(--s-3)' }}>
                  <i style={{ width: `${Math.round((p.done / p.eps) * 100)}%` }} />
                </div>
              </div>

              <div>
                <span className={p.status === '已完成' ? 'chip ok' : p.status === '制作中' ? 'chip warn' : 'chip mute'}>{p.status}</span>
                <div className="t-11" style={{ marginTop: 'var(--s-2)' }}>已出 {p.done}/{p.eps} 集</div>
              </div>

              <div style={{ textAlign: 'right' }}>
                <div className="t-12">花费 {p.spent} / {p.cap}</div>
                <div className="t-11">{p.score ? `质量分 ${p.score}/100` : '尚未评测'}</div>
              </div>
            </div>
          </Link>
        ))}
      </div>
    </PageShell>
  )
}
