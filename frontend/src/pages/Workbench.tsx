import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, type BudgetView, type RunDetail, type TimelineEvent } from '../api/client'
import PageShell from '../components/PageShell'
import PayloadView from '../components/PayloadView'
import { STAGES, STATE_LABEL, stateChip } from '../lib/constants'
import { DEMO_RUN, DEMO_TIMELINE } from '../lib/demo'

export default function Workbench() {
  const { runNo = '' } = useParams()
  const nav = useNavigate()
  const [run, setRun] = useState<RunDetail>(DEMO_RUN)
  const [events, setEvents] = useState<TimelineEvent[]>(DEMO_TIMELINE)
  const [budget, setBudget] = useState<BudgetView | null>(null)
  const [live, setLive] = useState(false)
  const [msg, setMsg] = useState('')
  const [comment, setComment] = useState('')
  const [nexting, setNexting] = useState(false)
  // 「查看产物」：展开的环节 + 已取回的产物缓存（切走再切回不重新拉）
  const [openStep, setOpenStep] = useState<string | null>(null)
  const [payloads, setPayloads] = useState<Record<string, unknown | 'none'>>({})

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

  async function toggleArtifact(stepKey: string) {
    if (openStep === stepKey) {
      setOpenStep(null)
      return
    }
    setOpenStep(stepKey)
    // 'none' 是上一次拉取失败（比如当时控制面还没上新端点）的缓存——重试而不是永远显示旧失败
    if (payloads[stepKey] === undefined || payloads[stepKey] === 'none') {
      setPayloads((p) => ({ ...p, [stepKey]: undefined }))
      try {
        const r = await api.artifact(runNo, stepKey)
        setPayloads((p) => ({ ...p, [stepKey]: r.found ? (r.payload ?? 'none') : 'none' }))
      } catch {
        setPayloads((p) => ({ ...p, [stepKey]: 'none' }))
      }
    }
  }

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
  const stageIdx = STAGES.findIndex((s) => s.key === run.stage)
  const stageLabel = stageIdx >= 0 ? STAGES[stageIdx].label : run.stage
  const nextStage = stageIdx >= 0 ? STAGES[stageIdx + 1] : undefined
  // 本阶段跑完 = 运行 SUCCEEDED 且每个环节都成功。这时再点「继续跑」没有任何环节可派发，
  // 必须给「进入下一阶段」的口子，否则用户会卡在「点了没反应」。
  const stageDone = run.status === 'SUCCEEDED' && run.steps.length > 0 && done === run.steps.length

  async function startNextStage() {
    if (!nextStage || !run.projectId) return
    setNexting(true)
    setMsg(`正在创建「${nextStage.label}」阶段的运行…`)
    try {
      const r = await api.createRun({
        stage: nextStage.key,
        projectId: run.projectId,
        budgetCredit: run.budgetCredit,
      })
      nav(`/runs/${r.runNo}/workbench`)
    } catch (e) {
      setMsg(`创建失败：${(e as Error).message}`)
      setNexting(false)
    }
  }

  return (
    <PageShell
      eyebrow="总览 · 创作工坊"
      title="创作工作台"
      sub="整集片子的总览：四个阶段跑到哪、花了多少、下一步点哪里。要改内容，去左侧对应阶段页。"
      stage={run.stage}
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
          {stageDone ? (
            nextStage ? (
              <button className="btn primary sm" onClick={startNextStage} disabled={nexting}>
                {nexting ? '创建中…' : `进入${nextStage.label}`}
              </button>
            ) : null
          ) : (
            <button className="btn primary sm" onClick={dispatch}>继续跑</button>
          )}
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
            <div className="t-13">
              {stageDone
                ? nextStage
                  ? `本阶段已完成 → ${nextStage.label}`
                  : '四个阶段全部完成'
                : gate
                  ? `等你确认：${gate.label}`
                  : '还有环节待跑，点「继续跑」'}
            </div>
          </div>

          {stageDone ? (
            nextStage ? (
              <button className="btn primary wide" onClick={startNextStage} disabled={nexting}>
                {nexting ? '正在创建…' : `开始${nextStage.label}`}
              </button>
            ) : (
              <div className="chip ok" style={{ justifyContent: 'center' }}>
                全流程已完成，去「素材包」看交付物
              </div>
            )
          ) : gate ? (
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
            <div className="t-16">{stageLabel} 阶段</div>
            <div className="t-12">已完成 {done} / {run.steps.length} 环节</div>
          </div>
          <div className="bar" style={{ marginTop: 'var(--s-3)' }}>
            <i style={{ width: `${Math.round((done / Math.max(1, run.steps.length)) * 100)}%` }} />
          </div>
        </div>

        {stageDone ? (
          <div className="card" style={{ borderColor: 'var(--accent)' }}>
            <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between' }}>
              <div className="t-16">{stageLabel}已全部完成</div>
              <span className="chip ok">{done} / {run.steps.length} 环节</span>
            </div>
            <div className="t-12" style={{ marginTop: 'var(--s-2)' }}>
              {nextStage
                ? `点下面的按钮会新建一个「${nextStage.label}」运行，项目的选题、题材、画风直接带过去。市场结论在本页「查看产物」里，写故事时可以对照着看。`
                : '四个阶段全部跑完，去「素材包」页看交付物与 AI 生成标识。'}
            </div>
            {nextStage ? (
              <button
                className="btn primary"
                style={{ marginTop: 'var(--s-3)' }}
                onClick={startNextStage}
                disabled={nexting}
              >
                {nexting ? '正在创建…' : `开始${nextStage.label}`}
              </button>
            ) : null}
          </div>
        ) : null}

        <div className="card">
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>
            本阶段环节
            <span className="t-11" style={{ marginLeft: 'var(--s-2)' }}>
              按依赖顺序从上到下跑；带「门」的环节跑完会停下来等你确认
            </span>
          </div>
          <div style={{ display: 'grid', gap: 'var(--s-2)' }}>
            {run.steps.map((s, i) => (
              <div key={s.stepKey}>
                <div
                  className="inset"
                  style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 90px 70px auto', alignItems: 'center', gap: 'var(--s-3)' }}
                >
                  <div>
                    <div className="t-13">
                      <span className="t-11" style={{ marginRight: 'var(--s-2)', color: 'var(--text-3)' }}>
                        {i + 1}
                      </span>
                      {s.label}
                      {s.isGate ? <span className="chip warn" style={{ marginLeft: 'var(--s-2)' }}>门</span> : null}
                    </div>
                    <div className="t-11">{s.stepKey}{s.revisionNo ? ` · 第 ${s.revisionNo} 轮修订` : ''}</div>
                  </div>
                  <span className={`chip ${stateChip(s.state)}`}>{STATE_LABEL[s.state] ?? s.state}</span>
                  <span className="t-11" style={{ textAlign: 'right' }}>{s.state}</span>
                  <button
                    className="btn sm"
                    onClick={() => void toggleArtifact(s.stepKey)}
                    disabled={s.state !== 'SUCCEEDED' && s.state !== 'WAITING_GATE'}
                    title={s.state === 'SUCCEEDED' || s.state === 'WAITING_GATE' ? '看这个环节生产了什么' : '环节跑完才能看产物'}
                  >
                    {openStep === s.stepKey ? '收起' : '查看产物'}
                  </button>
                </div>
                {openStep === s.stepKey ? (
                  <div className="inset" style={{ marginTop: 'var(--s-2)', padding: 'var(--s-3)' }}>
                    {payloads[s.stepKey] === undefined ? (
                      <div className="t-12" style={{ color: 'var(--text-3)' }}>读取中…</div>
                    ) : payloads[s.stepKey] === 'none' ? (
                      <div className="t-12" style={{ color: 'var(--text-3)' }}>
                        没取到产物：环节可能还没跑到落盘那一步，稍后刷新再试。
                      </div>
                    ) : (
                      <PayloadView payload={payloads[s.stepKey]} />
                    )}
                  </div>
                ) : null}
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
