import PageShell from '../components/PageShell'

const SECTIONS = [
  { h: '题材趋势', t: '近 90 天同类题材上新 47 部，头部集中在「都市规则怪谈」，均值完播率 38%。' },
  { h: '对标作品', t: '对标 A 用「一集一个规则」结构，第 3 集拉新最高；对标 B 强在画风统一，但节奏偏慢。' },
  { h: '受众与卖点', t: '18-30 岁为主，卖点是强反转与高密度冲突，单集需在前 8 秒给出第一个钩子。' },
  { h: '定位建议', t: '竖屏 3 分钟，单集 12-16 镜，前 3 集连续抛规则，第 4 集开始给人物动机。' },
]

export default function MarketPage() {
  return (
    <PageShell
      eyebrow="MARKET · 市场分析"
      title="市场分析报告"
      sub="报告看完确认方向，确认后才进故事开发"
      active="MARKET"
      right={<span className="chip warn">等你确认报告</span>}
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-3)' }}>
          <div className="t-16">这一步要你定的事</div>
          <div className="t-12">报告看完，确认题材方向能不能往下走。打回要写清哪一条判断不对。</div>
          <button className="btn ok wide">放行，进入故事开发</button>
          <button className="btn bad wide">打回重做</button>
          <div className="t-11">放行后会写一条 GATE_APPROVE 事件，时间线可查。</div>
        </div>
      }
    >
      <div style={{ display: 'grid', gap: 'var(--s-4)' }}>
        <div className="card">
          <div className="t-20">选题：深夜便利店</div>
          <div className="t-12">都市奇幻 · 悬疑 · 12 集 · 竖屏 3 分钟</div>
        </div>
        {SECTIONS.map((s) => (
          <div key={s.h} className="card">
            <div className="t-16" style={{ marginBottom: 'var(--s-2)' }}>{s.h}</div>
            <div className="t-13" style={{ color: 'var(--text-2)' }}>{s.t}</div>
          </div>
        ))}
        <div className="panel">
          <div className="t-11">产物引用</div>
          <div className="t-12" style={{ fontFamily: 'var(--mono)' }}>ref://market/&#123;runNo&#125;/market.report</div>
        </div>
      </div>
    </PageShell>
  )
}
