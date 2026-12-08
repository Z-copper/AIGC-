import PageShell from '../../components/PageShell'

const CASES = [
  { id: 'board-revise-loop', expect: 'ok', actual: 'ok', pass: true, detail: '判据 4/4 通过' },
  { id: 'market-comparables', expect: 'ok', actual: 'ok', pass: true, detail: '判据 1/1 通过' },
  { id: 'story-episode-turn', expect: 'ok', actual: 'ok', pass: true, detail: '判据 1/1 通过' },
  { id: 'media-budget-ceiling', expect: 'ok', actual: 'ok', pass: true, detail: '判据 1/1 通过' },
]

const RECONCILE = [
  { run: 'R20261208-0001', estimate: 546, actual: 552, delta: 6, note: '重出 1 镜' },
  { run: 'R20261208-0002', estimate: 560, actual: 560, delta: 0, note: '一次过' },
]

export default function AdminEvals() {
  return (
    <PageShell
      eyebrow="OPS · 评测与对账"
      title="评测与对账"
      sub="用例全绿才放行；对账看每一镜的预估与实扣差额"
      right={<span className="chip ok">回归门 PASS</span>}
    >
      <div style={{ display: 'grid', gap: 'var(--s-5)' }}>
        <div>
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>评测用例（4/4 通过）</div>
          <div className="shots">
            <div className="row head" style={{ gridTemplateColumns: '200px 90px 90px 70px minmax(0,1fr)' }}>
              <span>用例</span><span>期望</span><span>实际</span><span>结果</span><span>说明</span>
            </div>
            {CASES.map((c) => (
              <div key={c.id} className="row" style={{ gridTemplateColumns: '200px 90px 90px 70px minmax(0,1fr)' }}>
                <span className="t-12" style={{ fontFamily: 'var(--mono)' }}>{c.id}</span>
                <span className="t-11">{c.expect}</span>
                <span className="t-11">{c.actual}</span>
                <span className={c.pass ? 'chip ok' : 'chip bad'} style={{ justifySelf: 'start' }}>{c.pass ? '过' : '挂'}</span>
                <span className="t-11">{c.detail}</span>
              </div>
            ))}
          </div>
        </div>

        <div>
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>对账</div>
          <div className="shots">
            <div className="row head" style={{ gridTemplateColumns: '190px 90px 90px 80px minmax(0,1fr)' }}>
              <span>运行</span><span>预估</span><span>实扣</span><span>差额</span><span>说明</span>
            </div>
            {RECONCILE.map((r) => (
              <div key={r.run} className="row" style={{ gridTemplateColumns: '190px 90px 90px 80px minmax(0,1fr)' }}>
                <span className="t-11" style={{ fontFamily: 'var(--mono)' }}>{r.run}</span>
                <span className="t-12">{r.estimate}</span>
                <span className="t-12">{r.actual}</span>
                <span className={r.delta > 0 ? 'chip warn' : 'chip ok'} style={{ justifySelf: 'start' }}>{r.delta > 0 ? `+${r.delta}` : r.delta}</span>
                <span className="t-11">{r.note}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </PageShell>
  )
}
