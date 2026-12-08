import PageShell from '../components/PageShell'
import { DEMO_COST } from '../lib/demo'

export default function MediaPage() {
  const total = DEMO_COST.reduce((n, r) => n + r.credit, 0)
  const cap = 600

  return (
    <PageShell
      eyebrow="MEDIA · 出片"
      title="出片与花费"
      sub="先看预估，再出样片；样片满意才允许全量出片"
      active="MEDIA"
      right={<span className="chip warn">等你确认样片</span>}
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-3)' }}>
          <div>
            <div className="t-11">预估总花费</div>
            <div className="num">{total}</div>
            <div className="t-11">预算上限 {cap}</div>
            <div className="bar" style={{ marginTop: 'var(--s-2)' }}>
              <i style={{ width: `${Math.min(100, Math.round((total / cap) * 100))}%`, background: total > cap ? 'var(--danger)' : 'var(--series-1)' }} />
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
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>费用预估（按通道拆）</div>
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
