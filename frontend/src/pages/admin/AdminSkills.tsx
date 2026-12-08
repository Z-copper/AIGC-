import { useEffect, useState } from 'react'
import PageShell from '../../components/PageShell'
import { api, type SkillBlockData } from '../../api/client'

/**
 * 行业知识：skills/L1 下的规则块，每块带来源、许可、适用范围、失效条件。
 *
 * 目标口径是 28 块，现在只有 3 块。页面如实显示 3 / 28，不粉饰——
 * 缺的那些等 P2-7 补，但缺口必须一眼看得见。
 */
export default function AdminSkills() {
  const [data, setData] = useState<SkillBlockData | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.skillBlocks().then(setData).catch((e: Error) => setError(e.message))
  }, [])

  const gap = data ? Math.max(0, data.targetCount - data.count) : 0

  return (
    <PageShell
      eyebrow="OPS · 行业知识"
      title="工艺规则块"
      sub="按优先级塞进提示词，超预算整块丢弃；每块都要能说清来源和什么时候失效"
      right={data ? <span className="chip info">{data.count} / {data.targetCount} 块</span> : null}
    >
      {error ? <div className="card t-13" style={{ color: 'var(--danger)' }}>读取失败：{error}</div> : null}
      {!data && !error ? <div className="card t-12">读取中…</div> : null}

      {data ? (
        <div className="card" style={{ marginBottom: 'var(--s-4)', display: 'flex', gap: 'var(--s-4)', alignItems: 'center' }}>
          <span className="num">{data.count}</span>
          <div>
            <div className="t-13">已入库规则块</div>
            <div className="t-11">
              目标 {data.targetCount} 块，还缺 {gap} 块
              {Object.keys(data.byDomain).length
                ? '；已覆盖：' + Object.entries(data.byDomain).map(([k, v]) => `${k} ${v}`).join('、')
                : ''}
            </div>
          </div>
          <div style={{ marginLeft: 'auto', textAlign: 'right' }}>
            <div className="t-11">装配预算</div>
            <div className="t-13">按 task_type 绑定，超预算整块丢弃</div>
          </div>
        </div>
      ) : null}

      <div style={{ display: 'grid', gap: 'var(--s-3)' }}>
        {data?.blocks.map((b) => (
          <div className="card" key={b.blockCode}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--s-3)', marginBottom: 'var(--s-2)' }}>
              <span className="t-16">{b.name}</span>
              <span className="t-11" style={{ fontFamily: 'var(--mono)' }}>{b.blockCode}</span>
              <span className="chip mute">{b.domain}</span>
              <span className="chip mute">优先级 {b.priority}</span>
              <span className="t-11" style={{ marginLeft: 'auto' }}>{b.charLen} 字</span>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '76px minmax(0,1fr)', gap: '4px var(--s-3)', fontSize: 'var(--fs-12)' }}>
              <span style={{ color: 'var(--text-3)' }}>来源</span>
              <span>{b.source}</span>
              <span style={{ color: 'var(--text-3)' }}>许可</span>
              <span>{b.license}</span>
              <span style={{ color: 'var(--text-3)' }}>适用范围</span>
              <span>{b.appliesTo}</span>
              <span style={{ color: 'var(--text-3)' }}>失效条件</span>
              <span style={{ color: b.invalidWhen ? 'var(--text)' : 'var(--warning)' }}>
                {b.invalidWhen || '未标注——没有失效条件的规则会一直生效，改口径时容易漏'}
              </span>
              <span style={{ color: 'var(--text-3)' }}>绑定任务</span>
              <span className="t-11" style={{ fontFamily: 'var(--mono)' }}>
                {b.taskTypes.length ? b.taskTypes.join(' · ') : '未绑定'}
              </span>
            </div>
          </div>
        ))}
      </div>

      {data && data.count === 0 ? (
        <div className="card t-12">skills/L1 目录下没有规则块。</div>
      ) : null}
    </PageShell>
  )
}
