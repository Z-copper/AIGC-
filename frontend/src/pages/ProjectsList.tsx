import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import PageShell from '../components/PageShell'
import { api, type ProjectView } from '../api/client'
import { TOTAL_GATES } from '../lib/constants'

type TabKey = 'ALL' | ProjectView['displayStatus']

const TABS: Array<{ key: TabKey; label: string }> = [
  { key: 'ALL', label: '全部' },
  { key: '制作中', label: '制作中' },
  { key: '已完成', label: '已完成' },
  { key: '草稿', label: '草稿' },
]

const BADGE: Record<ProjectView['displayStatus'], string> = {
  已完成: 'ok',
  制作中: 'warn',
  草稿: 'mute',
}

/** 阶段中文名，角标上用。没有运行就不显示。 */
const STAGE_LABEL: Record<string, string> = {
  MARKET: '市场分析',
  STORY: '故事开发',
  BOARD: '分镜资产',
  MEDIA: '媒体生成',
}

export default function ProjectsList() {
  const nav = useNavigate()
  const [tab, setTab] = useState<TabKey>('ALL')
  const [items, setItems] = useState<ProjectView[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let alive = true
    api
      .projects()
      .then((list) => {
        if (alive) setItems(list)
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '读取项目失败')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [])

  const counts = useMemo(
    () => ({
      ALL: items.length,
      制作中: items.filter((p) => p.displayStatus === '制作中').length,
      已完成: items.filter((p) => p.displayStatus === '已完成').length,
      草稿: items.filter((p) => p.displayStatus === '草稿').length,
    }),
    [items],
  )

  const list = tab === 'ALL' ? items : items.filter((p) => p.displayStatus === tab)

  return (
    <PageShell
      eyebrow="FILMOGRAPHY · 项目库"
      title="我的项目"
      sub={`管理和追踪你的 AI 漫剧创作 · 全流程 ${TOTAL_GATES} 道人工确认`}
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
          <button key={t.key} className={`ftab ${tab === t.key ? 'on' : ''}`} onClick={() => setTab(t.key)}>
            {t.label}
            <span className="n">{String(counts[t.key]).padStart(2, '0')}</span>
          </button>
        ))}
      </div>

      {error ? (
        <div className="card" style={{ padding: 'var(--s-4)', color: 'var(--danger)' }}>
          控制面连不上：{error}
          <div className="t-11" style={{ marginTop: 6 }}>
            确认 http://localhost:8080 已启动，或刷新重试。
          </div>
        </div>
      ) : null}

      <div className="cardgrid">
        {loading ? (
          <div className="card" style={{ padding: 'var(--s-4)', color: 'var(--text-3)' }}>读取中…</div>
        ) : null}

        {!loading && !error && list.length === 0 ? (
          <div className="card" style={{ padding: 'var(--s-5)', color: 'var(--text-3)' }}>
            还没有项目。点右边「＋ 新建创作」开一个。
          </div>
        ) : null}

        {list.map((p) => {
          const target = p.runNo ? `/runs/${p.runNo}/workbench` : '/projects/new'
          const pct = p.stepsTotal > 0 ? Math.round((p.stepsDone / p.stepsTotal) * 100) : 0
          return (
            <div key={p.id} className="card" style={{ padding: 'var(--s-3)', cursor: 'pointer' }}>
              <Link to={target} style={{ textDecoration: 'none', color: 'inherit' }}>
                <div className="cover">
                  <div className="ph">{p.runNo ? `${STAGE_LABEL[p.stage] ?? p.stage} · 第 1 集` : '尚未开跑'}</div>
                  <span className={`badge ${BADGE[p.displayStatus] ?? 'mute'}`}>{p.displayStatus}</span>
                  <span className="shots">
                    {p.runNo ? `${p.stepsDone}/${p.stepsTotal} 环节` : '—'}
                  </span>
                  {p.displayStatus === '制作中' ? <div className="play">In Progress</div> : null}
                </div>

                <div style={{ padding: 'var(--s-3) var(--s-2) 0' }}>
                  <div className="t-16" style={{ lineHeight: 1.35 }}>{p.name}</div>
                  <div className="t-11" style={{ marginTop: 2 }}>
                    S {String(p.id).padStart(3, '0')} · {p.updated} · {p.topic}
                  </div>

                  <div className="bar" style={{ marginTop: 'var(--s-3)' }}>
                    <i style={{ width: `${pct}%` }} />
                  </div>

                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'baseline',
                      justifyContent: 'space-between',
                      marginTop: 'var(--s-2)',
                      gap: 'var(--s-2)',
                    }}
                  >
                    <span className="t-11">
                      {p.episodeCount} 集 · 花费 {p.spentCredit}/{p.budgetCredit || p.budgetPerEpisode}
                    </span>
                    <span className="t-11" style={{ color: 'var(--accent)', fontFamily: 'var(--font-mono, monospace)' }}>
                      {p.runNo ? p.runNo.slice(-4) : '未开跑'}
                    </span>
                  </div>
                </div>
              </Link>
            </div>
          )
        })}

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
