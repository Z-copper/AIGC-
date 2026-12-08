import PageShell from '../components/PageShell'

const EPISODES = [
  { no: 1, title: '凌晨三点的客人', turn: '客人买的东西，第二天出现在主角家里', words: 820 },
  { no: 2, title: '货架第二层', turn: '货架第二层多出一件从未上架的商品', words: 760 },
  { no: 3, title: '监控里的自己', turn: '监控拍到主角在店里做了他没做过的事', words: 910 },
]

const CHARACTERS = [
  { name: '主角 · 林晚', anchor: '@CHR-01', look: '黑发、旧卫衣、左手腕有疤', voice: '偏低、语速慢' },
  { name: '店长 · 老陈', anchor: '@CHR-02', look: '花白短发、围裙、总戴手套', voice: '沙哑、尾音上扬' },
]

export default function StoryPage() {
  return (
    <PageShell
      eyebrow="STORY · 故事开发"
      title="故事与剧本"
      sub="梗概、分集大纲、剧本，每一块都能打回并写意见"
      active="STORY"
      right={<span className="chip info">大纲已定 · 剧本待确认</span>}
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-3)' }}>
          <div className="t-16">本阶段 3 道门</div>
          <div className="t-12">故事大纲 → 分集拆分 → 剧本。每道门都要你点头才往下走。</div>
          <div className="inset">
            <div className="t-11">当前</div>
            <div className="t-13">剧本（第 1 集）</div>
          </div>
          <button className="btn ok wide">放行剧本</button>
          <button className="btn bad wide">打回改写</button>
        </div>
      }
    >
      <div style={{ display: 'grid', gap: 'var(--s-4)' }}>
        <div className="card">
          <div className="t-16">一句话故事</div>
          <div className="t-13" style={{ color: 'var(--text-2)', marginTop: 'var(--s-2)' }}>
            便利店夜班店员发现，凌晨三点进店的客人买的都不是店里的东西。
          </div>
        </div>

        <div className="card">
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>分集大纲</div>
          <div className="shots">
            <div className="row head" style={{ gridTemplateColumns: '40px minmax(0,1fr) minmax(0,1.4fr) 60px' }}>
              <span>集</span><span>标题</span><span>转折</span><span>字数</span>
            </div>
            {EPISODES.map((e) => (
              <div key={e.no} className="row" style={{ gridTemplateColumns: '40px minmax(0,1fr) minmax(0,1.4fr) 60px' }}>
                <span className="t-11">{e.no}</span>
                <span className="t-13">{e.title}</span>
                <span className="t-12">{e.turn}</span>
                <span className="t-11">{e.words}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>角色设定</div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 'var(--s-3)' }}>
            {CHARACTERS.map((c) => (
              <div key={c.name} className="inset">
                <div className="t-13">{c.name}</div>
                <div className="t-11" style={{ fontFamily: 'var(--mono)' }}>{c.anchor}</div>
                <div className="t-12" style={{ marginTop: 'var(--s-2)' }}>外貌锚点：{c.look}</div>
                <div className="t-12">音色：{c.voice}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </PageShell>
  )
}
