import PageShell from '../components/PageShell'

export default function FinalPage() {
  return (
    <PageShell
      eyebrow="MEDIA · 成片"
      title="成片与账单"
      sub="在线播放、下载，旁边是预估与实扣"
      active="MEDIA"
      right={<span className="chip ok">第 1 集已合成</span>}
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-3)' }}>
          <div className="t-16">账单</div>
          <div className="t-12">预估 546 · 实扣 552 · 差额 +6（重出 1 镜）</div>
          <div className="t-11">对账记录落 reconcile_record，可追溯到每一镜。</div>
          <button className="btn wide">下载成片</button>
          <button className="btn wide">导出剪映工程</button>
        </div>
      }
    >
      <div style={{ display: 'grid', gap: 'var(--s-4)' }}>
        <div className="card">
          <div style={{ height: 320, borderRadius: 'var(--r-md)', background: 'var(--surface-3)', display: 'grid', placeItems: 'center' }}>
            <span className="t-11">成片播放器</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'baseline', gap: 'var(--s-3)', marginTop: 'var(--s-4)' }}>
            <span className="t-16">第 1 集 · 凌晨三点的客人</span>
            <span className="t-12">3 分 02 秒 · 1080×1920 · 15 镜</span>
          </div>
        </div>

        <div className="card">
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>分集状态</div>
          {[
            { no: 1, name: '凌晨三点的客人', state: '已合成', ok: true },
            { no: 2, name: '货架第二层', state: '出片中', ok: false },
            { no: 3, name: '监控里的自己', state: '待出片', ok: false },
          ].map((e) => (
            <div key={e.no} className="inset" style={{ marginBottom: 'var(--s-2)', display: 'flex', justifyContent: 'space-between' }}>
              <span className="t-13">第 {e.no} 集 · {e.name}</span>
              <span className={`chip ${e.ok ? 'ok' : 'mute'}`}>{e.state}</span>
            </div>
          ))}
        </div>
      </div>
    </PageShell>
  )
}
