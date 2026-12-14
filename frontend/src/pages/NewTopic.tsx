import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import PageShell from '../components/PageShell'
import { api } from '../api/client'

const PRESET_GENRES = ['都市奇幻', '悬疑推理', '校园怪谈', '古代言情']
const CUSTOM_GENRE = '__custom__'

export default function NewTopic() {
  const nav = useNavigate()
  const [topic, setTopic] = useState('深夜便利店')
  const [genre, setGenre] = useState('都市奇幻')
  const [customGenre, setCustomGenre] = useState('')
  const [eps, setEps] = useState(12)
  const [budget, setBudget] = useState(600)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const effectiveGenre = genre === CUSTOM_GENRE ? customGenre.trim() : genre

  // 与网关的默认 14 镜、每镜 4 秒及 mock 价表一致
  const estimatePerEpisode = 14 * (2 + 4 * 8 + 4 + 1)
  const estimate = eps * estimatePerEpisode
  const validNumbers = Number.isInteger(eps) && eps > 0 && Number.isInteger(budget) && budget > 0

  async function create() {
    setBusy(true)
    setErr('')
    try {
      // 先落项目，再开运行：项目库要有这一条，否则跑完在列表里找不到
      const project = await api.createProject({
        name: topic.trim().slice(0, 24) || '未命名项目',
        topic: topic.trim(),
        genre: effectiveGenre,
        episodeCount: eps,
        budgetPerEpisode: budget,
      })
      const run = await api.createRun({ stage: 'MARKET', projectId: project.id, budgetCredit: budget })
      nav(`/runs/${run.runNo}/workbench`)
    } catch (e) {
      setErr((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <PageShell
      eyebrow="NEW · 新建创作"
      title="新建选题"
      sub="填完立刻能看到预估，不用等跑完才发现超预算"
      right={<button className="btn" onClick={() => nav('/projects')}>返回项目库</button>}
    >
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 320px', gap: 'var(--s-5)' }}>
        <div className="card" style={{ display: 'grid', gap: 'var(--s-4)' }}>
          <div className="field">
            <label>选题</label>
            <input value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="一句话说清讲什么" />
          </div>
          <div className="field">
            <label>题材</label>
            <select value={genre} onChange={(e) => setGenre(e.target.value)}>
              {PRESET_GENRES.map((g) => (
                <option key={g}>{g}</option>
              ))}
              <option value={CUSTOM_GENRE}>自定义…</option>
            </select>
          </div>
          {genre === CUSTOM_GENRE ? (
            <div className="field">
              <label>自定义题材</label>
              <input
                value={customGenre}
                onChange={(e) => setCustomGenre(e.target.value)}
                placeholder="比如：赛博修仙、规则怪谈直播"
              />
              <div className="t-11" style={{ marginTop: 'var(--s-2)' }}>
                市场分析会把自定义题材映射到市面上最贴近的题材族，给出对标关键词和竞争烈度。
              </div>
            </div>
          ) : null}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 'var(--s-4)' }}>
            <div className="field">
              <label>集数</label>
              <input type="number" min="1" step="1" value={eps} onChange={(e) => setEps(Number(e.target.value))} />
            </div>
            <div className="field">
              <label>单集预算上限（积分）</label>
              <input type="number" min="1" step="1" value={budget} onChange={(e) => setBudget(Number(e.target.value))} />
            </div>
          </div>
          <div className="field">
            <label>备注（可留空）</label>
            <textarea rows={3} placeholder="比如：主角要有个记忆点，结尾留钩子" />
          </div>
          {err ? <div className="t-12" style={{ color: 'var(--danger)' }}>创建失败：{err}</div> : null}
          <div style={{ display: 'flex', gap: 'var(--s-3)' }}>
            <button className="btn primary" onClick={create} disabled={busy || !topic.trim() || !effectiveGenre || !validNumbers}>
              {busy ? '正在建项目…' : '创建项目并开始市场分析'}
            </button>
            <button className="btn" onClick={() => nav('/projects')}>取消</button>
          </div>
        </div>

        <div className="panel" style={{ display: 'grid', gap: 'var(--s-4)', alignContent: 'start' }}>
          <div className="t-16">预估</div>
          <div>
            <div className="num">{estimate}</div>
            <div className="t-11">模拟媒体积分（{eps} 集 × 约 {estimatePerEpisode}）</div>
          </div>
          <div className="inset">
            <div className="t-12">单集预算上限 {budget}</div>
            <div className="bar" style={{ marginTop: 'var(--s-2)' }}>
              <i
                style={{
                  width: `${budget > 0 ? Math.min(100, Math.round((estimatePerEpisode / budget) * 100)) : 0}%`,
                  background: estimatePerEpisode > budget ? 'var(--danger)' : 'var(--series-1)',
                }}
              />
            </div>
            <div className="t-11" style={{ marginTop: 'var(--s-2)' }}>
              {estimatePerEpisode > budget ? '单集媒体预估超出上限' : '单集媒体预估在上限内，出片前还会再确认一次'}
            </div>
          </div>
          <div className="t-11">
            按默认镜头数和模拟价表估算，出片前会重新计算。
          </div>
        </div>
      </div>
    </PageShell>
  )
}
