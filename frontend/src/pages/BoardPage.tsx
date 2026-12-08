import { useState } from 'react'
import PageShell from '../components/PageShell'
import { DEMO_SHOTS } from '../lib/demo'

/** 分镜页：主区是镜头表（一镜一行），被打回整行标红并直接写原因；右栏是选中镜头。 */
export default function BoardPage() {
  const [sel, setSel] = useState(2)
  const shot = DEMO_SHOTS.find((s) => s.no === sel) ?? DEMO_SHOTS[0]
  const bad = DEMO_SHOTS.filter((s) => s.bad).length

  return (
    <PageShell
      eyebrow="BOARD · 分镜表"
      title="分镜表"
      sub="一镜一行；被打回的整行标红，原因直接写在行内"
      active="BOARD"
      right={
        <>
          <span className="chip warn">{bad} 镜待改</span>
          <span className="chip ok">已出图 12/15</span>
          <button className="btn sm">只重写被打回的 {bad} 镜</button>
        </>
      }
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-4)' }}>
          <div>
            <div className="t-11">选中</div>
            <div className="t-16">SHOT {String(shot.no).padStart(3, '0')} · {shot.size}</div>
          </div>
          <div style={{ height: 132, borderRadius: 'var(--r-md)', background: 'var(--surface-3)', display: 'grid', placeItems: 'center' }}>
            <span className="t-11">{shot.hasImage ? '首帧已出' : '首帧未出'}</span>
          </div>
          <div className="inset">
            <div className="t-11">时长</div>
            <div className="t-13">{shot.sec}s（区间 3–15）</div>
          </div>
          <div className="inset">
            <div className="t-11">参考素材</div>
            <div className="t-12">@CHR-01 已绑定 · @SCN-01 已绑定</div>
          </div>
          {shot.bad ? <div className="inset" style={{ color: 'var(--danger)' }}>{shot.why}</div> : null}
          <button className="btn wide">重出这一镜</button>
        </div>
      }
    >
      <div className="card" style={{ marginBottom: 'var(--s-4)', display: 'flex', gap: 'var(--s-3)', alignItems: 'center' }}>
        <span className="t-16">第 1 集 · 15 镜 · 62 秒</span>
        <span className="chip mute">表格视图</span>
        <span className="t-11" style={{ marginLeft: 'auto' }}>放弃原因是直接写进行内的，不用悬停</span>
      </div>

      <div className="shots">
        <div className="row head">
          <span>镜</span><span>景别</span><span>时长</span><span>动作 / 原因</span><span>首帧</span><span>视频</span><span>状态</span>
        </div>
        {DEMO_SHOTS.map((s) => (
          <div
            key={s.no}
            className={`row ${s.no === sel ? 'active' : ''} ${s.bad ? 'bad' : ''}`}
            onClick={() => setSel(s.no)}
            style={{ cursor: 'pointer' }}
          >
            <span className="t-11">{String(s.no).padStart(3, '0')}</span>
            <span className="t-11">{s.size}</span>
            <span>{s.sec}s</span>
            <span>
              <span className="t-13">{s.action}</span>
              {s.bad ? <span className="why">{s.why}</span> : null}
            </span>
            <span className={s.hasImage ? 'thumb' : 'thumb empty'} />
            <span className={s.hasVideo ? 'thumb' : 'thumb empty'} />
            <span className={`chip ${s.bad ? 'bad' : s.hasVideo ? 'ok' : 'mute'}`}>
              {s.bad ? '待改' : s.hasVideo ? '已出片' : '待出片'}
            </span>
          </div>
        ))}
      </div>
    </PageShell>
  )
}
