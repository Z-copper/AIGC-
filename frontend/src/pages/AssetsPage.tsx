import PageShell from '../components/PageShell'

const ASSETS = [
  { kind: '角色', anchor: '@CHR-01', name: '林晚', views: 3, ready: true },
  { kind: '角色', anchor: '@CHR-02', name: '老陈', views: 3, ready: true },
  { kind: '场景', anchor: '@SCN-01', name: '便利店夜内', views: 2, ready: true },
  { kind: '场景', anchor: '@SCN-02', name: '店外街道', views: 2, ready: false },
  { kind: '道具', anchor: '@PRP-01', name: '旧收银机', views: 1, ready: false },
]

export default function AssetsPage() {
  return (
    <PageShell
      eyebrow="BOARD · 资产"
      title="资产与定妆图"
      sub="角色三视图、场景图、道具清单；不满意可以重出"
      active="BOARD"
      right={<span className="chip ok">角色 2/2 已定妆</span>}
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-3)' }}>
          <div className="t-16">锚点规则</div>
          <div className="t-12">
            角色只用 @CHR-xx，场景 @SCN-xx，道具 @PRP-xx。分镜里引用的锚点必须在这里存在，否则锚点校验直接打回。
          </div>
          <div className="inset">
            <div className="t-11">道具三态</div>
            <div className="t-12">未出现 / 已出现 / 已消耗，跨镜沿用靠这个记。</div>
          </div>
        </div>
      }
    >
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(232px, 1fr))', gap: 'var(--s-4)' }}>
        {ASSETS.map((a) => (
          <div key={a.anchor} className="card">
            <div style={{ height: 132, borderRadius: 'var(--r-md)', background: a.ready ? 'var(--surface-3)' : 'transparent', border: a.ready ? 'none' : '1px dashed var(--line-strong)', display: 'grid', placeItems: 'center' }}>
              <span className="t-11">{a.ready ? `三视图 ${a.views} 张` : '未生成'}</span>
            </div>
            <div style={{ marginTop: 'var(--s-3)', display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
              <span className="t-14">{a.name}</span>
              <span className="chip mute">{a.kind}</span>
            </div>
            <div className="t-11" style={{ fontFamily: 'var(--mono)' }}>{a.anchor}</div>
            <div style={{ display: 'flex', gap: 'var(--s-2)', marginTop: 'var(--s-3)' }}>
              <button className="btn sm">重绘</button>
              <button className="btn sm">上传</button>
            </div>
          </div>
        ))}
      </div>
    </PageShell>
  )
}
