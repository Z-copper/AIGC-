import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, type MarketView, type RunDetail } from '../api/client'
import PageShell from '../components/PageShell'
import { DEMO_RUN } from '../lib/demo'

const HEAT: Record<string, string> = {
  HOT: '🔥 热度高',
  RISING: '📈 上升期',
  STABLE: '➖ 平稳',
  COOLING: '📉 退潮',
}

const VERDICT_LABEL: Record<string, { text: string; cls: string }> = {
  PASS: { text: '建议通过', cls: 'chip ok' },
  COND: { text: '有条件通过', cls: 'chip warn' },
  FAIL: { text: '建议换方向', cls: 'chip bad' },
}

function Empty({ what }: { what: string }) {
  return (
    <div className="card">
      <div className="t-16" style={{ marginBottom: 'var(--s-2)' }}>{what}</div>
      <div className="t-12" style={{ color: 'var(--text-3)' }}>
        该环节还没跑到，跑完会自动亮出来。
      </div>
    </div>
  )
}

export default function MarketPage() {
  const { runNo = '' } = useParams()
  const [m, setM] = useState<MarketView | null>(null)
  const [run, setRun] = useState<RunDetail>(DEMO_RUN)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')

  const load = useCallback(async () => {
    try {
      const [mv, d] = await Promise.all([api.marketView(runNo), api.detail(runNo)])
      setM(mv)
      setRun(d)
      setErr('')
    } catch (e) {
      setErr((e as Error).message)
    }
  }, [runNo])

  useEffect(() => {
    void load()
    const timer = setInterval(() => void load(), 2500)
    return () => clearInterval(timer)
  }, [load])

  const reportGate = run.steps.find(
    (s) => s.stepKey === 'market.report' && s.state === 'WAITING_GATE',
  )

  async function decide(decision: 'APPROVE' | 'REVISE') {
    setMsg(decision === 'APPROVE' ? '放行中…' : '打回中…')
    try {
      await api.decide(runNo, 'market.report', decision, decision === 'APPROVE' ? '市场页确认' : '市场页打回')
      setMsg(decision === 'APPROVE' ? '已放行，进入故事开发' : '已打回，等待修订')
      await load()
    } catch (e) {
      setMsg(`操作失败：${(e as Error).message}`)
    }
  }

  return (
    <PageShell
      eyebrow="MARKET · 市场分析"
      title="市场分析报告"
      sub="报告看完确认方向，确认后才进故事开发"
      active="MARKET"
      right={
        <>
          {reportGate ? <span className="chip warn">等你确认报告</span> : <span className="chip info">{run.runNo || runNo}</span>}
          <button className="btn primary sm" onClick={() => void load()}>刷新</button>
        </>
      }
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-3)' }}>
          <div className="t-16">这一步要你定的事</div>
          <div className="t-12">报告看完，确认题材方向能不能往下走。打回要写清哪一条判断不对。</div>
          {reportGate ? (
            <>
              <button className="btn ok wide" onClick={() => void decide('APPROVE')}>放行，进入故事开发</button>
              <button className="btn bad wide" onClick={() => void decide('REVISE')}>打回重做</button>
            </>
          ) : (
            <div className="t-11" style={{ color: 'var(--text-3)' }}>
              报告环节还没到门，或者已确认过。推进情况看创作工坊。
            </div>
          )}
          {msg ? <div className="t-11">{msg}</div> : null}
          <div className="t-11">放行后会写一条 GATE_APPROVE 事件，时间线可查。</div>
        </div>
      }
    >
      {err ? (
        <div className="card" style={{ padding: 'var(--s-4)', color: 'var(--danger)' }}>读取失败：{err}</div>
      ) : null}

      {!m ? (
        <div className="card" style={{ padding: 'var(--s-4)', color: 'var(--text-3)' }}>读取中…</div>
      ) : (
        <div style={{ display: 'grid', gap: 'var(--s-4)' }}>
          {m.topic ? (
            <div className="card">
              <div className="t-20" style={{ marginBottom: 'var(--s-2)' }}>
                选题拆解 · {m.topic.subgenre}
              </div>
              <div className="t-12" style={{ color: 'var(--text-2)' }}>{m.topic.coreConflict}</div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 'var(--s-3)', marginTop: 'var(--s-3)' }}>
                <div className="inset">
                  <div className="t-11">主角</div>
                  <div className="t-13">{m.topic.protagonist}</div>
                </div>
                <div className="inset">
                  <div className="t-11">受众</div>
                  <div className="t-13">{m.topic.targetReader}</div>
                </div>
              </div>
              {m.topic.hookLines.length > 0 ? (
                <div className="inset" style={{ marginTop: 'var(--s-3)' }}>
                  <div className="t-11">开头三秒钩子</div>
                  {m.topic.hookLines.map((h) => (
                    <div key={h} className="t-13">「{h}」</div>
                  ))}
                </div>
              ) : null}
            </div>
          ) : (
            <Empty what="选题拆解" />
          )}

          {/* 自定义题材的市面映射：只有跑出 subgenreMatch 时才亮 */}
          {m.topic && m.topic.subgenreMatch ? (
            <div className="card" style={{ borderColor: 'var(--accent)' }}>
              <div className="t-16" style={{ marginBottom: 'var(--s-2)' }}>市面题材对标</div>
              <div className="t-13" style={{ color: 'var(--text-2)' }}>{m.topic.subgenreMatch}</div>
              {m.topic.marketKeywords.length > 0 ? (
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 'var(--s-2)', marginTop: 'var(--s-3)' }}>
                  {m.topic.marketKeywords.map((k) => (
                    <span key={k} className="chip info">{k}</span>
                  ))}
                </div>
              ) : null}
              <div className="t-11" style={{ marginTop: 'var(--s-3)', color: 'var(--text-3)' }}>
                自定义题材已归一到「{m.topic.subgenre}」主赛道，下游环节按主赛道推进；对标关键词可拿去内容平台搜竞品验证。
              </div>
            </div>
          ) : null}

          {m.trend ? (
            <div className="card">
              <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: 'var(--s-3)' }}>
                <div className="t-16">题材趋势 · {m.trend.genre}</div>
                <span className="chip info">{HEAT[m.trend.heatLevel] ?? m.trend.heatLevel} · 观察窗 {m.trend.windowMonths} 个月</span>
              </div>
              <div style={{ display: 'grid', gap: 'var(--s-2)' }}>
                {m.trend.trends.map((t) => (
                  <div key={t.name} className="inset">
                    <div className="t-13">{t.name}</div>
                    <div className="t-11" style={{ color: 'var(--text-2)' }}>{t.evidence}</div>
                    <div className="t-11" style={{ color: 'var(--accent)' }}>对本作：{t.implication}</div>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <Empty what="题材趋势" />
          )}

          {m.competitor ? (
            <div className="card">
              <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>对标作品</div>
              <div style={{ display: 'grid', gap: 'var(--s-2)' }}>
                {m.competitor.comparables.map((c) => (
                  <div key={c.title} className="inset" style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 90px', gap: 'var(--s-3)' }}>
                    <div>
                      <div className="t-13">{c.title} · {c.platform}</div>
                      <div className="t-11" style={{ color: 'var(--text-2)' }}>可借：{c.why}</div>
                      <div className="t-11" style={{ color: 'var(--accent)' }}>缺口：{c.gap}</div>
                    </div>
                    <span className="chip info" style={{ justifySelf: 'end' }}>{HEAT[c.heatLevel] ?? c.heatLevel}</span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <Empty what="对标作品" />
          )}

          {m.positioning ? (
            <div className="card">
              <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>定位建议</div>
              <div className="inset">
                <div className="t-11">一句话定位</div>
                <div className="t-13">{m.positioning.positioning}</div>
              </div>
              <div className="inset" style={{ marginTop: 'var(--s-2)' }}>
                <div className="t-11">差异化</div>
                <div className="t-13">{m.positioning.differentiation}</div>
              </div>
              <div className="t-11" style={{ marginTop: 'var(--s-3)' }}>
                规格：{m.positioning.formatSpec.aspectRatio} · 单集约 {m.positioning.formatSpec.episodeMinutes} 分钟 · {m.positioning.formatSpec.shotCountRange} 镜
              </div>
              {m.positioning.riskNotes.length > 0 ? (
                <div className="t-11" style={{ marginTop: 'var(--s-2)', color: 'var(--text-3)' }}>
                  风险：{m.positioning.riskNotes.join('；')}
                </div>
              ) : null}
            </div>
          ) : (
            <Empty what="定位建议" />
          )}

          {m.report ? (
            <div className="card">
              <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: 'var(--s-2)' }}>
                <div className="t-16">报告结论</div>
                <span className={VERDICT_LABEL[m.report.verdict]?.cls ?? 'chip mute'}>
                  {VERDICT_LABEL[m.report.verdict]?.text ?? m.report.verdict}
                </span>
              </div>
              <div className="t-13" style={{ color: 'var(--text-2)' }}>{m.report.summary}</div>
              {m.report.risks.length > 0 ? (
                <div className="t-11" style={{ marginTop: 'var(--s-3)', color: 'var(--text-3)' }}>
                  风险清单：{m.report.risks.join('；')}
                </div>
              ) : null}
            </div>
          ) : (
            <Empty what="报告结论（市场阶段门）" />
          )}
        </div>
      )}
    </PageShell>
  )
}
