import { useEffect, useState } from 'react'
import PageShell from '../../components/PageShell'
import { api, type AuditData, type AuditDetail, type AuditRun } from '../../api/client'

/**
 * 运行审计：每次运行的完整记录 + 出过问题的环节 + 断点续跑。
 *
 * 「续跑」调用的是现成的 POST /api/runs/{runNo}/dispatch：调度器会从当前状态
 * 往下推到下一个停下的原因。已经跑完的运行点它不会有副作用，只是立刻返回。
 */
export default function AdminAudit() {
  const [data, setData] = useState<AuditData | null>(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState<string>('')
  const [detail, setDetail] = useState<AuditDetail | null>(null)
  const [hint, setHint] = useState('')

  useEffect(() => {
    api.audit().then(setData).catch((e: Error) => setError(e.message))
  }, [])

  const expand = (runNo: string) => {
    if (open === runNo) {
      setOpen('')
      setDetail(null)
      return
    }
    setOpen(runNo)
    setDetail(null)
    api.auditDetail(runNo).then(setDetail).catch(() => setDetail(null))
  }

  const resume = async (runNo: string) => {
    setHint(`正在触发 ${runNo} …`)
    try {
      const r = await api.dispatch(runNo)
      setHint(`${runNo}：${r.hint}`)
    } catch (e) {
      setHint(`${runNo} 触发失败：${(e as Error).message}`)
    }
  }

  const stateChip = (r: AuditRun) => {
    if (r.failedSteps > 0) return <span className="chip bad">失败 {r.failedSteps}</span>
    if (r.escalatedSteps > 0) return <span className="chip warn">转人工 {r.escalatedSteps}</span>
    if (r.status === 'SUCCEEDED') return <span className="chip ok">已完成</span>
    return <span className="chip mute">{r.status}</span>
  }

  return (
    <PageShell
      eyebrow="OPS · 运行审计"
      title="运行记录与断点续跑"
      sub="每次运行的状态、花费、失败与重试；点开看是哪几个环节出的问题"
      right={data ? <span className="chip info">{data.count} 次运行</span> : null}
    >
      {error ? <div className="card t-13" style={{ color: 'var(--danger)' }}>读取失败：{error}</div> : null}
      {!data && !error ? <div className="card t-12">读取中…</div> : null}
      {hint ? <div className="card t-12" style={{ marginBottom: 'var(--s-3)' }}>{hint}</div> : null}

      {data && data.count === 0 ? <div className="card t-12">还没有任何运行记录。</div> : null}

      {data && data.count > 0 ? (
        <div className="shots">
          <div
            className="row head"
            style={{ gridTemplateColumns: '150px 70px 132px 58px 82px 50px 78px 116px' }}
          >
            <span>运行</span><span>阶段</span><span>状态</span><span>环节</span><span>花费</span>
            <span>重试</span><span>时间</span><span>操作</span>
          </div>
          {data.runs.map((r) => (
            <div key={r.runNo}>
              <div
                className="row"
                style={{ gridTemplateColumns: '150px 70px 132px 58px 82px 50px 78px 116px', cursor: 'pointer' }}
                onClick={() => expand(r.runNo)}
              >
                <span className="t-12" style={{ fontFamily: 'var(--mono)' }}>{r.runNo}</span>
                <span className="t-12">{r.stage}</span>
                <span>{stateChip(r)}</span>
                <span className="t-12">{r.stepsTotal}</span>
                <span className="t-12">{r.spentCredit}/{r.budgetCredit}</span>
                <span className={r.revisedSteps > 0 ? 'chip warn' : 't-11'}>{r.revisedSteps}</span>
                <span className="t-11">{r.createTime?.slice(5, 16)}</span>
                <span style={{ display: 'flex', gap: 'var(--s-2)' }}>
                  <button
                    className="btn sm"
                    onClick={(e) => { e.stopPropagation(); void resume(r.runNo) }}
                  >
                    续跑
                  </button>
                  <button className="btn sm" onClick={(e) => { e.stopPropagation(); expand(r.runNo) }}>
                    {open === r.runNo ? '收起' : '详情'}
                  </button>
                </span>
              </div>

              {open === r.runNo ? (
                <div style={{ background: 'var(--surface-2)', padding: 'var(--s-3) var(--s-4)', borderBottom: '1px solid var(--line)' }}>
                  {!detail ? (
                    <div className="t-11">读取中…</div>
                  ) : detail.faults.length === 0 ? (
                    <div className="t-11">这次运行没有失败、转人工或修订记录。</div>
                  ) : (
                    <div style={{ display: 'grid', gap: 4 }}>
                      {detail.faults.map((f) => (
                        <div key={f.stepKey} className="t-12" style={{ display: 'flex', gap: 'var(--s-3)' }}>
                          <span style={{ fontFamily: 'var(--mono)', minWidth: 160 }}>{f.stepKey}</span>
                          <span className={f.state === 'FAILED' ? 'chip bad' : f.state === 'ESCALATED' ? 'chip warn' : 'chip mute'}>
                            {f.state}
                          </span>
                          <span className="t-11">已修订 {f.revisionNo} 轮</span>
                          {f.gate ? <span className="chip warn">人工门</span> : null}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      ) : null}

      <div className="t-11" style={{ marginTop: 'var(--s-4)' }}>
        「续跑」走的是调度器的同一个入口：从当前状态往下推，直到下次该停的地方。
        已完成的运行点它不会有副作用。
      </div>
    </PageShell>
  )
}
