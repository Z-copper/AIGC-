import PageShell from '../../components/PageShell'

const ROWS = [
  { run: 'R20261208-0001', project: '深夜便利店', cap: 600, reserved: 120, spent: 246, left: 354 },
  { run: 'R20261208-0002', project: '最后一个快递', cap: 600, reserved: 0, spent: 588, left: 12 },
]

export default function AdminBudget() {
  return (
    <PageShell
      eyebrow="OPS · 预算与额度"
      title="预算"
      sub="预占在派发时冻结，实扣在结果回执后写入；两轮修订各占一份预算，不会重复计"
      right={<span className="chip mute">第一期只读</span>}
    >
      <div className="shots">
        <div className="row head" style={{ gridTemplateColumns: '190px minmax(0,1fr) 80px 90px 80px 80px' }}>
          <span>运行</span><span>项目</span><span>上限</span><span>已预占</span><span>已实扣</span><span>剩余</span>
        </div>
        {ROWS.map((r) => (
          <div key={r.run} className="row" style={{ gridTemplateColumns: '190px minmax(0,1fr) 80px 90px 80px 80px' }}>
            <span className="t-11" style={{ fontFamily: 'var(--mono)' }}>{r.run}</span>
            <span className="t-13">{r.project}</span>
            <span className="t-12">{r.cap}</span>
            <span className="t-12">{r.reserved}</span>
            <span className="t-12">{r.spent}</span>
            <span className={r.left < 60 ? 'chip bad' : 'chip ok'} style={{ justifySelf: 'start' }}>{r.left}</span>
          </div>
        ))}
      </div>
      <div className="t-11" style={{ marginTop: 'var(--s-4)' }}>
        口径：预占在派发时冻结，实扣在结果回执后写入；两轮修订各占一份预算，不会重复计。
      </div>
    </PageShell>
  )
}
