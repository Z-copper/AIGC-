import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, type BudgetView, type RunDetail, type TimelineEvent } from '../api/client'
import PageShell from '../components/PageShell'
import { STATE_LABEL, stateChip } from '../lib/constants'
import { DEMO_RUN, DEMO_TIMELINE } from '../lib/demo'

export default function Workbench() {
  const { runNo = '' } = useParams()
  const [run, setRun] = useState<RunDetail>(DEMO_RUN)
  const [events, setEvents] = useState<TimelineEvent[]>(DEMO_TIMELINE)
  const [budget, setBudget] = useState<BudgetView | null>(null)
  const [live, setLive] = useState(false)
  const [msg, setMsg] = useState('')
  const [comment, setComment] = useState('')

  const load = useCallback(async () => {
    try {
      const [d, t] = await Promise.all([api.detail(runNo), api.timeline(runNo)])
      setRun(d)
      setEvents(t.events)
      setLive(true)
      // 预算独立取：取不到不影响主页面
      api.budget(runNo).then(setBudget).catch(() => setBudget(null))
    } catch {
      setLive(false) // 没有这个运行号就退回占位数据，页面不白屏
    }
  }, [runNo])

  useEffect(() => {
    void load()
    // 调度器在后台推进，页面靠轮询跟上；停下来（门/完成/刹车）也照轮询，代价很小
    const timer = setInterval(() => {
      void load()
    }, 2500)
    return () => clearInterval(timer)
  }, [load])

  const gate = run.steps.find((s) => s.state === 'WAITING_GATE')

  async function dispatch() {
    setMsg('已提交推进…')
    try {
      const r = await api.dispatch(runNo)
      setMsg(r.hint)
      await load()
    } catch (e) {
      setMsg(`触发失败：${(e as Error).message}`)
    }
  }

  async function decide(decision: 'APPROVE' | 'REVISE') {
    if (!gate) return
    setMsg(decision === 'APPROVE' ? '放行中…' : '打回中…')
    try {
      await api.decide(runNo, gate.stepKey, decision, comment)
      setComment('')
      await load()
      setMsg(decision === 'APPROVE' ? '已放行' : '已打回，等待修订')
    } catch (e) {
      setMsg(`操作失败：${(e as Error).message}`)
    }
  }

  const done = run.steps.filter((s) => s.state === 'SUCCEEDED').length

  return (
    <PageShell
      eyebrow="STAGE · 创作工坊"
      title="创作工作台"
      sub="跑到哪、花了多少、下一步谁来动，一屏看清"
      active={run.stage}
      right={
        <>
          {live ? (
            <span className={run.status === 'RUNNING' ? 'chip warn' : 'chip ok'}>
              {run.status === 'RUNNING' ? '推进中' : '已连控制面'}
            </span>
          ) : (
            <span className="chip mute">占位数据</span>
          )}
          <span className="chip info">{run.runNo || runNo}</span>
          <button className="btn primary sm" onClick={dispatch}>继续跑</button>
        </>
      }
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-4)' }}>
          <div>
            <div className="t-11">预算</div>
            <div className="num">{budget ? budget.actual : run.spentCredit}</div>
            <div className="t-11">
              已实扣 · 上限 {budget ? budget.limit : run.budgetCredit}
              {budget && budget.reserved > 0 ? ` · 预占 ${budget.reserved}` : ''}
            </div>
            <div className="bar" style={{ marginTop: 'var(--s-2)' }}>
              <i
                style={{
                  width: `${Math.min(
                    100,
                    Math.round(
                      ((budget ? budget.actual + budget.reserved : run.spentCredit) /
                        (budget ? budget.limit : run.budgetCredit)) * 100,
                    ),
                  )}%`,
                  background: budget?.brake === 'BRAKED' ? 'var(--danger)' : undefined,
                }}
              />
            </div>
            {budget?.brake === 'BRAKED' ? (
              <div className="chip bad" style={{ marginTop: 'var(--s-2)' }}>预算已刹车，等调高上限</div>
            ) : null}
            {budget && (budget.llmTokens ?? 0) > 0 ? (
              <div className="t-11" style={{ marginTop: 'var(--s-2)' }}>
                文本模型已用 {budget.llmTokens} token
              </div>
            ) : null}
          </div>

          <div className="inset">
            <div className="t-11">下一步</div>
            <div className="t-13">{gate ? `等你确认：${gate.label}` : '继续跑即可'}</div>
          </div>

          {gate ? (
            <div style={{ display: 'grid', gap: 'var(--s-3)' }}>
              <div className="field">
                <label>打回意见（打回时填）</label>
                <textarea rows={3} value={comment} onChange={(e) => setComment(e.target.value)}
                  placeholder="说清哪不行、怎么改" />
              </div>
              <button className="btn ok wide" onClick={() => decide('APPROVE')}>放行，进入下一环节</button>
              <button className="btn bad wide" onClick={() => decide('REVISE')}>打回，让 Agent 改</button>
            </div>
          ) : (
            <button className="btn primary wide" onClick={dispatch}>继续跑</button>
          )}

          {msg ? <div className="t-11">{msg}</div> : null}
        </div>
      }
    >
      <div style={{ display: 'grid', gap: 'var(--s-4)' }}>
        <div className="card">
          <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between' }}>
            <div className="t-16">{run.stage} 阶段</div>
            <div className="t-12">已完成 {done} / {run.steps.length} 环节</div>
          </div>
          <div className="bar" style={{ marginTop: 'var(--s-3)' }}>
            <i style={{ width: `${Math.round((done / Math.max(1, run.steps.length)) * 100)}%` }} />
          </div>
        </div>

        <div className="card">
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>本阶段环节</div>
          <div style={{ display: 'grid', gap: 'var(--s-2)' }}>
            {run.steps.map((s) => (
              <div
                key={s.stepKey}
                className="inset"
                style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 90px 70px', alignItems: 'center', gap: 'var(--s-3)' }}
              >
                <div>
                  <div className="t-13">
                    {s.label}
                    {s.isGate ? <span className="chip warn" style={{ marginLeft: 'var(--s-2)' }}>门</span> : null}
                  </div>
                  <div className="t-11">{s.stepKey}{s.revisionNo ? ` · 第 ${s.revisionNo} 轮修订` : ''}</div>
                </div>
                <span className={`chip ${stateChip(s.state)}`}>{STATE_LABEL[s.state] ?? s.state}</span>
                <span className="t-11" style={{ textAlign: 'right' }}>{s.state}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>时间线（最后几条）</div>
          <div style={{ display: 'grid', gap: 6 }}>
            {events.slice(-6).map((e) => (
              <div key={`${e.seq}-${e.type}`} className="t-12" style={{ display: 'grid', gridTemplateColumns: '44px 150px 110px minmax(0,1fr)', gap: 'var(--s-3)' }}>
                <span className="t-11">#{e.seq}</span>
                <span>{e.step}</span>
                <span>{e.type}</span>
                <span className="t-11">{e.remark ?? ''}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </PageShell>
  )
}
