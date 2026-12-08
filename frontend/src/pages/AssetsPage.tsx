import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, type CastMember, type CastView, type PackageView } from '../api/client'
import PageShell from '../components/PageShell'
import { DEMO_CAST } from '../lib/demo'
import { isRealImage } from '../lib/media'

const VIEW_LABEL: Record<string, string> = { FRONT: '正面', SIDE: '侧面', BACK: '背面' }
const VIEW_ORDER = ['FRONT', 'SIDE', 'BACK']

/** 图片位：真图用 img，mock 或缺失用占位块，绝不假装有图。 */
function ViewTile({
  view,
  src,
  name,
  big,
}: {
  view: string
  src?: string
  name: string
  big?: boolean
}) {
  const real = isRealImage(src)
  const style = {
    height: big ? 260 : 66,
    borderRadius: 'var(--r-md)',
    background: 'var(--surface-3)',
    border: '1px solid var(--line)',
    display: 'grid',
    placeItems: 'center',
    overflow: 'hidden',
  } as const

  if (real) {
    return (
      <div style={style}>
        <img
          src={src}
          alt={`${name} ${VIEW_LABEL[view] ?? view}`}
          style={{ width: '100%', height: '100%', objectFit: 'cover' }}
        />
      </div>
    )
  }

  return (
    <div style={{ ...style, border: src ? '1px solid var(--line)' : '1px dashed var(--line-strong)' }}>
      <div style={{ textAlign: 'center' }}>
        <div className="t-20" style={{ color: 'var(--text-3)' }}>{name.slice(0, 1)}</div>
        <div className="t-11">{VIEW_LABEL[view] ?? view}{src ? ' · Mock 占位' : ' · 缺图'}</div>
      </div>
    </div>
  )
}

function Chip({ decision }: { decision: CastMember['decision'] }) {
  if (decision === 'APPROVE') return <span className="chip ok">已确认满意</span>
  if (decision === 'REVISE') return <span className="chip bad">已打回待重出</span>
  return <span className="chip warn">待你审查</span>
}

export default function AssetsPage() {
  const { runNo = '' } = useParams()
  const [cast, setCast] = useState<CastView>(DEMO_CAST)
  const [live, setLive] = useState(false)
  const [comment, setComment] = useState<Record<string, string>>({})
  const [pkg, setPkg] = useState<PackageView | null>(null)
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState('')

  const load = useCallback(async () => {
    try {
      const d = await api.cast(runNo)
      setCast(d)
      setLive(true)
      void api.packageView(runNo).then(setPkg).catch(() => setPkg(null))
    } catch {
      setLive(false) // 没有这个运行就退回占位数据，页面不白屏
    }
  }, [runNo])

  useEffect(() => {
    void load()
  }, [load])

  async function review(member: CastMember, decision: 'APPROVE' | 'REVISE') {
    const text = (comment[member.anchor] ?? '').trim()
    if (decision === 'REVISE' && !text) {
      setMsg('不满意要写清哪里不对，否则 Agent 无从改起')
      return
    }
    setBusy(member.anchor)
    setMsg('')
    try {
      const d = await api.reviewCast(runNo, member.anchor, decision, text)
      setCast(d)
      setComment((c) => ({ ...c, [member.anchor]: '' }))
      setMsg(decision === 'APPROVE' ? `${member.name}：已确认满意` : `${member.name}：已打回，等重出`)
    } catch (e) {
      setMsg(`操作失败：${(e as Error).message}`)
    } finally {
      setBusy('')
    }
  }

  async function approveGate() {
    setBusy('gate')
    try {
      await api.decide(runNo, 'board.refimage', 'APPROVE', '人物外观全部确认')
      setMsg('定妆图这道门已放行，进入分镜排布')
      await load()
    } catch (e) {
      setMsg(`放行失败：${(e as Error).message}`)
    } finally {
      setBusy('')
    }
  }

  const total = cast.members.length

  return (
    <PageShell
      eyebrow="BOARD · 资产"
      title="人物外观审查"
      sub="出完定妆图先给你看：逐个角色确认像不像，不满意写清哪里不对，重出后再确认"
      active="BOARD"
      right={
        <>
          {live ? <span className="chip ok">已连控制面</span> : <span className="chip mute">占位数据</span>}
          <span className={cast.approved === total && total > 0 ? 'chip ok' : 'chip warn'}>
            已确认 {cast.approved}/{total}
          </span>
          {cast.canApprove ? (
            <button className="btn primary" onClick={approveGate} disabled={busy === 'gate'}>
              全部满意，放行这道门
            </button>
          ) : null}
        </>
      }
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-4)' }}>
          <div>
            <div className="t-11">当前轮次</div>
            <div className="t-16">第 {cast.revisionNo + 1} 次出图</div>
            <div className="t-11" style={{ marginTop: 4 }}>门状态：{cast.gateState}</div>
          </div>
          <div className="inset">
            <div className="t-11">审查规则</div>
            <div className="t-12">
              每个角色单独确认。全过才允许「放行这道门」；打回要写意见，重出后所有角色重新确认，上一轮结论不沿用。
            </div>
          </div>
          <div className="inset">
            <div className="t-11">锁定项</div>
            <div className="t-12">发型、疤痕、手套这类标志特征会锁进身份锚点，重出时不允许漂移。</div>
          </div>
          {msg ? <div className="t-12" style={{ color: 'var(--text-2)' }}>{msg}</div> : null}
        </div>
      }
    >
      <div style={{ display: 'grid', gap: 'var(--s-4)' }}>
        {cast.members.map((m) => (
          <div key={m.anchor} className="card">
            <div style={{ display: 'grid', gridTemplateColumns: '220px minmax(0,1fr)', gap: 'var(--s-5)' }}>
              <ViewTile view="FRONT" src={m.views.FRONT} name={m.name} big />

              <div style={{ display: 'grid', gap: 'var(--s-3)', alignContent: 'start' }}>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 'var(--s-3)' }}>
                  <span className="t-20">{m.name}</span>
                  <span className="chip mute" style={{ fontFamily: 'var(--mono)' }}>{m.anchor}</span>
                  <Chip decision={m.decision} />
                </div>

                <div className="t-13" style={{ color: 'var(--text-2)' }}>
                  外观锚点：{m.look || '（产物未给出）'}
                </div>

                <div style={{ display: 'flex', gap: 'var(--s-2)' }}>
                  {VIEW_ORDER.map((v) => (
                    <div key={v} style={{ width: 96 }}>
                      <ViewTile view={v} src={m.views[v]} name={m.name} />
                      <div className="t-11" style={{ textAlign: 'center', marginTop: 4 }}>
                        {VIEW_LABEL[v]}{m.views[v] ? '' : ' 缺'}
                      </div>
                    </div>
                  ))}
                </div>

                {m.comment ? (
                  <div
                    className="inset t-12"
                    style={{ color: m.decision === 'REVISE' ? 'var(--danger)' : 'var(--text-2)' }}
                  >
                    你的意见：{m.comment}
                  </div>
                ) : null}

                <div className="field">
                  <label>不满意的话，写清哪里不对</label>
                  <textarea
                    rows={2}
                    value={comment[m.anchor] ?? ''}
                    onChange={(e) => setComment((c) => ({ ...c, [m.anchor]: e.target.value }))}
                    placeholder="比如：背面图缺失；手套细节看不清；脸型和第 1 集不一致"
                  />
                </div>

                <div style={{ display: 'flex', gap: 'var(--s-2)' }}>
                  <button className="btn ok" onClick={() => review(m, 'APPROVE')} disabled={busy === m.anchor}>
                    满意，就这个
                  </button>
                  <button className="btn bad" onClick={() => review(m, 'REVISE')} disabled={busy === m.anchor}>
                    不满意，重出
                  </button>
                  <span className="t-11" style={{ alignSelf: 'center' }}>
                    {m.reviewedAt ? `上次审查 ${m.reviewedAt}` : '尚未审查'}
                  </span>
                </div>
              </div>
            </div>
          </div>
        ))}

        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--s-2)', marginBottom: 'var(--s-2)' }}>
            <span className="t-16">素材包</span>
            {pkg?.live ? (
              <span className="chip ok">{pkg.files?.length ?? 0} 个文件</span>
            ) : (
              <span className="chip mute">还没跑到产物落盘</span>
            )}
          </div>
          <div className="t-12">
            全部产物按运行号打包。图片与视频为 AI 生成，按《人工智能生成合成内容标识办法》，外发必须保留 AI 标识，不得抹除后冒充实拍。
          </div>
          {pkg?.live && (pkg.files?.length ?? 0) > 0 ? (
            <div className="shots" style={{ marginTop: 'var(--s-3)' }}>
              <div className="row head" style={{ gridTemplateColumns: 'minmax(0,1.6fr) 90px 110px 110px' }}>
                <span>文件</span><span>类型</span><span>AI 标识</span><span>大小</span>
              </div>
              {pkg.files?.slice(0, 12).map((f) => (
                <div key={f.name} className="row" style={{ gridTemplateColumns: 'minmax(0,1.6fr) 90px 110px 110px' }}>
                  <span className="t-12" style={{ fontFamily: 'var(--mono)' }}>{f.name}</span>
                  <span className="t-11">{f.kind === 'image' ? '图片' : f.kind === 'video' ? '视频' : f.kind === 'data' ? '数据' : '其他'}</span>
                  <span>
                    {f.aiGenerated ? <span className="chip warn">AI 生成</span> : <span className="chip mute">—</span>}
                  </span>
                  <span className="t-11">{f.sizeBytes > 1_000_000 ? `${(f.sizeBytes / 1_000_000).toFixed(1)} MB` : `${Math.round(f.sizeBytes / 1000)} KB`}</span>
                </div>
              ))}
              {(pkg.files?.length ?? 0) > 12 ? (
                <div className="t-11" style={{ color: 'var(--text-3)' }}>
                  其余 {pkg.files!.length - 12} 个文件见 .artifacts/{'{'}runNo{'}'}/ 目录。
                </div>
              ) : null}
            </div>
          ) : null}
        </div>

        <div className="card">
          <div className="t-16" style={{ marginBottom: 'var(--s-2)' }}>场景与道具</div>
          <div className="t-12">
            场景图与道具清单在分镜阶段一起审；道具跨镜要记三态（未出现 / 已出现 / 已消耗），对不上即断裂。
          </div>
          <div style={{ display: 'flex', gap: 'var(--s-2)', marginTop: 'var(--s-3)', flexWrap: 'wrap' }}>
            <span className="chip mute">@SCN-01 便利店夜内</span>
            <span className="chip mute">@SCN-02 店外街道 · 未生成</span>
            <span className="chip mute">@PRP-01 旧收银机 · 未生成</span>
          </div>
        </div>
      </div>
    </PageShell>
  )
}
