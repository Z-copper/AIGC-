import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, type MediaView } from '../api/client'
import PageShell from '../components/PageShell'
import { DEMO_COST } from '../lib/demo'

/**
 * 出片与花费：每镜花费直接来自 media.estimate 产物的 clips——
 * 控制面不重新算价，页面上每一分钱都能溯源到估价产物。
 */
export default function MediaPage() {
  const { runNo = '' } = useParams()
  const [data, setData] = useState<MediaView | null>(null)

  const load = useCallback(async () => {
    if (!runNo) return
    try {
      setData(await api.mediaView(runNo))
    } catch {
      setData(null)
    }
  }, [runNo])

  useEffect(() => {
    void load()
  }, [load])

  const live = !!data?.live
  const clips = live ? (data?.clips ?? []) : []
  const perShot = live
    ? clips.reduce<Record<number, number>>((acc, c) => {
        acc[c.shotNo] = (acc[c.shotNo] ?? 0) + c.credit
        return acc
      }, {})
    : {}
  const total = live ? (data?.totalCredit ?? 0) : DEMO_COST.reduce((n, r) => n + r.credit, 0)
  const cap = live ? Math.max(data?.budgetCredit ?? 0, total) : 600

  return (
    <PageShell
      eyebrow="MEDIA · 出片"
      title="出片与花费"
      sub="先看预估，再出样片；样片满意才允许全量出片。每镜花费可溯源到估价产物"
      active="MEDIA"
      right={
        live ? (
          <span className="chip ok">已读产物</span>
        ) : (
          <span className="chip mute">{runNo ? '还没跑到估价环节 · 占位数据' : '占位数据'}</span>
        )
      }
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-3)' }}>
          <div>
            <div className="t-11">{live ? '预估总花费' : '占位数据 · 预估总花费'}</div>
            <div className="num">{total}</div>
            <div className="t-11">预算上限 {cap}</div>
            <div className="bar" style={{ marginTop: 'var(--s-2)' }}>
              <i
                style={{
                  width: `${cap ? Math.min(100, Math.round((total / cap) * 100)) : 0}%`,
                  background: total > cap ? 'var(--danger)' : 'var(--series-1)',
                }}
              />
            </div>
          </div>
          <button className="btn primary wide">出样片（先出 2 镜）</button>
          <button className="btn wide">全量出片</button>
          <div className="t-11">样片确认过才允许全量，避免整集白烧积分。</div>
        </div>
      }
    >
      <div style={{ display: 'grid', gap: 'var(--s-4)' }}>
        <div className="card">
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>
            {live ? '每镜花费（来自估价产物 clips）' : '费用预估（占位数据）'}
          </div>
          {live ? (
            <div className="shots">
              <div className="row head" style={{ gridTemplateColumns: '70px minmax(0,1fr) 90px 110px' }}>
                <span>镜号</span><span>通道</span><span>时长</span><span>花费(积分)</span>
              </div>
              {clips.map((c) => (
                <div key={c.shotNo} className="row" style={{ gridTemplateColumns: '70px minmax(0,1fr) 90px 110px' }}>
                  <span className="t-11">#{String(c.shotNo).padStart(3, '0')}</span>
                  <span className="t-12">{c.provider}</span>
                  <span className="t-11">{c.durationSec}s</span>
                  <span className="t-13" style={{ textAlign: 'right' }}>{perShot[c.shotNo] ?? c.credit}</span>
                </div>
              ))}
              {clips.length === 0 ? (
                <div className="t-12" style={{ color: 'var(--text-3)' }}>估价产物里还没有 clips。</div>
              ) : null}
            </div>
          ) : (
            <div className="shots">
              <div className="row head" style={{ gridTemplateColumns: 'minmax(0,1fr) 60px 80px 90px' }}>
                <span>通道</span><span>单位</span><span>数量</span><span>积分</span>
              </div>
              {DEMO_COST.map((r) => (
                <div key={r.channel} className="row" style={{ gridTemplateColumns: 'minmax(0,1fr) 60px 80px 90px' }}>
                  <span className="t-13">{r.channel}</span>
                  <span className="t-11">{r.unit}</span>
                  <span className="t-12">{r.qty}</span>
                  <span className="t-13" style={{ textAlign: 'right' }}>{r.credit}</span>
                </div>
              ))}
            </div>
          )}
          <div className="t-11" style={{ marginTop: 'var(--s-3)' }}>
            单价来自 price_table，改价要同步改 media-gateway 的价表种子。
          </div>
        </div>

        <div className="card">
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>样片</div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 'var(--s-4)' }}>
            {['SHOT 001 · 推门进店', 'SHOT 003 · 全景空间'].map((t) => (
              <div key={t}>
                <div style={{ height: 168, borderRadius: 'var(--r-md)', background: 'var(--surface-3)', display: 'grid', placeItems: 'center' }}>
                  <span className="t-11">样片预览</span>
                </div>
                <div className="t-12" style={{ marginTop: 'var(--s-2)' }}>{t}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </PageShell>
  )
}
