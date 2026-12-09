import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import PageShell from '../../components/PageShell'
import { api, type JudgeRuleData } from '../../api/client'

/**
 * 质量规矩：能机器判的那批判据，带范围、严重度、对应事故和改法。
 *
 * 数据读 judge_rule 表，而表的种子由 Python 侧 `runtime.py --dump-rules` 生成——
 * 判据的真源始终是 judges/rules.py，页面只是它的投影。
 * 以前这页写死「7 条判据」，实际是 17 条，那种假数字比空页面更糟。
 */
const SCOPE_LABEL: Record<string, string> = {
  SHOT: '分镜',
  ASSET: '资产',
  SCRIPT: '剧本',
  EPISODE: '分集',
  MARKET: '市场',
  MEDIA: '媒体',
  STORY: '故事',
  GLOBAL: '全局',
}

export default function AdminRules() {
  const [data, setData] = useState<JudgeRuleData | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.judgeRules().then(setData).catch((e: Error) => setError(e.message))
  }, [])

  const gap = data ? Math.max(0, data.targetCount - data.count) : 0

  return (
    <PageShell
      eyebrow="OPS · 规则与判据"
      title="质量规矩"
      sub="能机器判的先机器判；判不了的留给语义评审。每条都要能追到一次真实的坑"
      right={data ? <span className="chip info">{data.count} / {data.targetCount} 条</span> : null}
    >
      {error ? <div className="card t-13" style={{ color: 'var(--danger)' }}>读取失败：{error}</div> : null}
      {!data && !error ? <div className="card t-12">读取中…</div> : null}

      {data ? (
        <div className="card" style={{ marginBottom: 'var(--s-4)', display: 'flex', gap: 'var(--s-4)', alignItems: 'center' }}>
          <span className="num">{data.count}</span>
          <div>
            <div className="t-13">已落地判据</div>
            <div className="t-11">
              目标 {data.targetCount} 条，还缺 {gap} 条；已覆盖：
              {Object.entries(data.byScope).map(([k, v]) => `${SCOPE_LABEL[k] ?? k} ${v}`).join('、')}
            </div>
          </div>
          <div style={{ marginLeft: 'auto' }}>
            <Link className="btn sm" to="/admin/skills">看规则块（{SCOPE_LABEL.SHOT}等工艺知识）</Link>
          </div>
        </div>
      ) : null}

      {data && data.count === 0 ? (
        <div className="card t-12">
          还没有判据种子。先跑
          <code> python runtime.py --dump-rules </code>
          生成，再按 schema.sql 末尾的种子段落入库。
        </div>
      ) : null}

      {data && data.count > 0 ? (
        <div className="shots">
          <div
            className="row head"
            style={{ gridTemplateColumns: '212px 60px 56px minmax(0,1fr) minmax(0,1.15fr)' }}
          >
            <span>判据</span><span>范围</span><span>级别</span><span>对应的事</span><span>怎么改</span>
          </div>
          {data.rules.map((r) => (
            <div
              key={r.ruleCode}
              className="row"
              style={{ gridTemplateColumns: '212px 60px 56px minmax(0,1fr) minmax(0,1.15fr)' }}
            >
              <span className="t-12" style={{ fontFamily: 'var(--mono)' }}>{r.ruleCode}</span>
              <span className="t-12">{SCOPE_LABEL[r.scope] ?? r.scope}</span>
              <span>
                <span className={r.severity === 'BLOCK' ? 'chip bad' : 'chip warn'}>
                  {r.severity === 'BLOCK' ? '拦截' : '提醒'}
                </span>
              </span>
              <span className="t-11">{r.incidentRef || <span style={{ color: 'var(--text-3)' }}>—</span>}</span>
              <span className="t-11">{r.fixHint || '—'}</span>
            </div>
          ))}
        </div>
      ) : null}

      <div className="t-11" style={{ marginTop: 'var(--s-4)' }}>
        拦截级判据不通过会触发修订轮，两轮修不好转人工；提醒级只记录不拦。
        判据定义在 <code>backend/python/agent_runtime/judges/rules.py</code>，改判据请改代码再重新种子化。
      </div>
    </PageShell>
  )
}
