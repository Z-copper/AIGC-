import { useEffect, useState } from 'react'
import PageShell from '../../components/PageShell'
import { api, type WorkflowData } from '../../api/client'

/**
 * 流程模板：四个阶段的环节编排，标出哪些环节要停下来等人确认。
 * 数据来自 DagRegistry（内存里的 workflow.dag），不是另一份副本——
 * 页面看到的编排就是调度器实际执行的那份。
 */
export default function AdminWorkflow() {
  const [data, setData] = useState<WorkflowData | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.workflow().then(setData).catch((e: Error) => setError(e.message))
  }, [])

  return (
    <PageShell
      eyebrow="OPS · 流程模板"
      title="四阶段环节编排"
      sub="环节与人工门由 workflow.dag 定义，调度器按它推进；这里只读，改动请改 DAG 文件"
      right={
        data ? (
          <span className="chip info">
            {data.totalNodes} 环节 · {data.totalGates} 道确认
          </span>
        ) : null
      }
    >
      {error ? <div className="card t-13" style={{ color: 'var(--danger)' }}>读取失败：{error}</div> : null}
      {!data && !error ? <div className="card t-12">读取中…</div> : null}

      <div style={{ display: 'grid', gap: 'var(--s-4)' }}>
        {data?.stages.map((s) => (
          <div className="card" key={s.stage} style={{ padding: 'var(--s-4)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--s-3)', marginBottom: 'var(--s-3)' }}>
              <span className="t-16">{s.label}</span>
              <span className="t-11" style={{ fontFamily: 'var(--mono)' }}>{s.stage}</span>
              <span className="chip mute">{s.nodes.length} 环节</span>
              <span className="chip warn">{s.gates} 道门</span>
              <span className="t-11" style={{ marginLeft: 'auto' }}>预占合计 {s.credits} 积分</span>
            </div>

            <div className="shots">
              <div
                className="row head"
                style={{ gridTemplateColumns: 'minmax(0,1.1fr) 96px minmax(0,1.4fr) 46px 52px' }}
              >
                <span>环节键</span><span>名称</span><span>前置依赖</span><span>门</span><span>预占</span>
              </div>
              {s.nodes.map((n) => (
                <div
                  key={n.stepKey}
                  className={`row ${n.gate ? 'active' : ''}`}
                  style={{ gridTemplateColumns: 'minmax(0,1.1fr) 96px minmax(0,1.4fr) 46px 52px' }}
                >
                  <span className="t-11" style={{ fontFamily: 'var(--mono)' }}>{n.stepKey}</span>
                  <span className="t-13">{n.label}</span>
                  <span className="t-11">
                    {n.dependsOn.length ? n.dependsOn.join('、') : '—'}
                  </span>
                  <span>
                    {n.gate ? <span className="chip warn">门</span> : <span className="t-11">—</span>}
                  </span>
                  <span className="t-12">{n.credit}</span>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      {data ? (
        <div className="t-11" style={{ marginTop: 'var(--s-4)' }}>
          带「门」的环节跑完会停在 <code>WAITING_GATE</code>，等人放行或打回才继续。
          全流程预占合计 {data.totalCredits} 积分，媒体阶段真正花钱的环节预占写 0，以网关报价为准。
        </div>
      ) : null}
    </PageShell>
  )
}
