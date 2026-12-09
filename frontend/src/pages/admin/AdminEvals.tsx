import { useEffect, useState } from 'react'
import PageShell from '../../components/PageShell'
import { api, type EvalData } from '../../api/client'

/**
 * 评测中心：套件、用例分层、最近的回归运行。
 *
 * 以前这页是写死的常量（4 条用例 + 2 条对账），文档写着「评测中心读 eval_run」，
 * 但后端根本没有评测接口，库里 eval_case 也是 0 条。
 * 现在数据来自 eval_suite / eval_case / eval_run 三张表，由 scripts/sync_eval_cases.py 灌入。
 *
 * DEV / HOLDOUT 是哈希稳定分层的：DEV 用来调参，HOLDOUT 只在回归门里跑，
 * 拿 HOLDOUT 调提示词等于作弊，这条界线要能从页面上看出来。
 */
export default function AdminEvals() {
  const [data, setData] = useState<EvalData | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.evals().then(setData).catch((e: Error) => setError(e.message))
  }, [])

  const last = data?.runs?.[0]

  return (
    <PageShell
      eyebrow="OPS · 评测与回归"
      title="评测中心"
      sub="用例全部来自真实事故：判据反例、正例、任务矩阵。DEV 调参，HOLDOUT 只进回归门"
      right={data ? <span className="chip info">{data.suites.length} 套 · {data.totalCases} 条</span> : null}
    >
      {error ? <div className="card t-13" style={{ color: 'var(--danger)' }}>读取失败：{error}</div> : null}
      {!data && !error ? <div className="card t-12">读取中…</div> : null}

      {data ? (
        <div style={{ display: 'grid', gap: 'var(--s-5)' }}>
          <div className="card" style={{ display: 'flex', gap: 'var(--s-5)', flexWrap: 'wrap' }}>
            <div>
              <div className="t-11">套件</div>
              <div className="num">{data.suites.length}</div>
            </div>
            <div>
              <div className="t-11">用例</div>
              <div className="num">{data.totalCases}</div>
            </div>
            <div>
              <div className="t-11">DEV / HOLDOUT</div>
              <div className="num">{data.dev} / {data.holdout}</div>
            </div>
            <div>
              <div className="t-11">负例 / 正例</div>
              <div className="num">{data.neg} / {data.pos}</div>
            </div>
          </div>

          <div>
            <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>套件明细</div>
            <div className="shots">
              <div className="row head" style={{ gridTemplateColumns: 'minmax(0,1fr) 120px 70px 70px 70px 60px 60px' }}>
                <span>套件</span><span>环节</span><span>用例</span><span>DEV</span><span>HOLDOUT</span><span>正</span><span>负</span>
              </div>
              {data.suites.map((s) => (
                <div key={s.suiteCode} className="row" style={{ gridTemplateColumns: 'minmax(0,1fr) 120px 70px 70px 70px 60px 60px' }}>
                  <span className="t-12" style={{ fontFamily: 'var(--mono)' }}>{s.suiteCode}</span>
                  <span className="t-11">{s.agentName}</span>
                  <span className="t-12">{s.caseCount}</span>
                  <span className="t-11">{s.dev}</span>
                  <span className="t-11">{s.holdout}</span>
                  <span className="t-11">{s.pos}</span>
                  <span className="t-11">{s.neg}</span>
                </div>
              ))}
            </div>
          </div>

          <div>
            <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>回归运行</div>
            {data.runs.length === 0 ? (
              <div className="card t-12">
                还没跑过评测。跑一次：<code style={{ fontFamily: 'var(--mono)' }}>python -m eval_runner.runner</code>
                ，结果会落到 eval_run 表，这里就能看到通过率。
              </div>
            ) : (
              <div className="shots">
                <div className="row head" style={{ gridTemplateColumns: '110px 150px 100px minmax(0,1fr)' }}>
                  <span>分层</span><span>模型</span><span>通过率</span><span>时间</span>
                </div>
                {data.runs.map((r, i) => (
                  <div key={`${r.createTime}-${i}`} className="row" style={{ gridTemplateColumns: '110px 150px 100px minmax(0,1fr)' }}>
                    <span className="t-11">{r.split}</span>
                    <span className="t-11" style={{ fontFamily: 'var(--mono)' }}>{r.model}</span>
                    <span className={r.passRate === null ? 'chip mute' : r.passRate >= 0.95 ? 'chip ok' : 'chip warn'}
                      style={{ justifySelf: 'start' }}>
                      {r.passRate === null ? '—' : `${Math.round(r.passRate * 100)}%`}
                    </span>
                    <span className="t-11">{r.createTime}</span>
                  </div>
                ))}
              </div>
            )}
            {last ? (
              <div className="t-11" style={{ marginTop: 'var(--s-2)', color: 'var(--text-3)' }}>
                最近一次：{last.split} 分层，通过率 {last.passRate === null ? '未记录' : `${Math.round(last.passRate * 100)}%`}
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </PageShell>
  )
}
