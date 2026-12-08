import { useEffect, useState } from 'react'
import PageShell from '../../components/PageShell'
import { api, type ReconcileData } from '../../api/client'

/**
 * 对账中心：预估 vs 实扣。
 *
 * 现在一条记录都没有——媒体阶段还没真正走过网关出片，对账表自然是空的。
 * 空态要说清「为什么空」，不能显示成「一切正常」。
 */
export default function AdminReconcile() {
  const [data, setData] = useState<ReconcileData | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.reconcile().then(setData).catch((e: Error) => setError(e.message))
  }, [])

  const diffTone = (d: number) => (d === 0 ? 'chip mute' : Math.abs(d) <= 5 ? 'chip warn' : 'chip bad')

  return (
    <PageShell
      eyebrow="OPS · 对账中心"
      title="预估与实扣对账"
      sub="每次出片跑完写一条：预估多少、实际扣多少、差在哪"
      right={data ? <span className="chip info">{data.count} 条记录</span> : null}
    >
      {error ? <div className="card t-13" style={{ color: 'var(--danger)' }}>读取失败：{error}</div> : null}
      {!data && !error ? <div className="card t-12">读取中…</div> : null}

      {data ? (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 'var(--s-4)', marginBottom: 'var(--s-4)' }}>
          <div className="card">
            <div className="t-11">预估合计</div>
            <div className="num">{data.totalEst}</div>
          </div>
          <div className="card">
            <div className="t-11">实际合计</div>
            <div className="num">{data.totalActual}</div>
          </div>
          <div className="card">
            <div className="t-11">差异</div>
            <div className="num" style={{ color: data.totalDiff === 0 ? 'var(--text)' : 'var(--danger)' }}>
              {data.totalDiff > 0 ? '+' : ''}{data.totalDiff}
            </div>
          </div>
        </div>
      ) : null}

      {data && data.count === 0 ? (
        <div className="card">
          <div className="t-14" style={{ marginBottom: 'var(--s-2)' }}>还没有对账记录</div>
          <div className="t-12">
            对账记录在媒体阶段跑完写一条。当前还没有运行走到 <code>media.reconcile</code>，
            所以这里为空——不是「全都对得上」，是「还没对过」。
          </div>
        </div>
      ) : null}

      {data && data.count > 0 ? (
        <div className="shots">
          <div
            className="row head"
            style={{ gridTemplateColumns: '160px 80px 84px 84px 60px minmax(0,1fr) 130px' }}
          >
            <span>运行</span><span>阶段</span><span>预估</span><span>实扣</span><span>差异</span>
            <span>差异说明</span><span>时间</span>
          </div>
          {data.records.map((r) => (
            <div
              key={r.runNo + r.createTime}
              className="row"
              style={{ gridTemplateColumns: '160px 80px 84px 84px 60px minmax(0,1fr) 130px' }}
            >
              <span className="t-12" style={{ fontFamily: 'var(--mono)' }}>{r.runNo}</span>
              <span className="t-12">{r.stage}</span>
              <span className="t-12">{r.estTotal}</span>
              <span className="t-12">{r.actualTotal}</span>
              <span><span className={diffTone(r.diff)}>{r.diff > 0 ? '+' : ''}{r.diff}</span></span>
              <span className="t-11">{r.diffDetail || '—'}</span>
              <span className="t-11">{r.createTime}</span>
            </div>
          ))}
        </div>
      ) : null}
    </PageShell>
  )
}
