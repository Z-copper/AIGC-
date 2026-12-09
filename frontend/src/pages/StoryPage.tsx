import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, type StepView, type StoryCharacter, type StoryPremise, type StoryView } from '../api/client'
import PageShell from '../components/PageShell'
import { isRealImage } from '../lib/media'

const VIEW_LABEL: Record<string, string> = { FRONT: '正面', SIDE: '侧面', BACK: '背面' }
const VIEW_ORDER = ['FRONT', 'SIDE', 'BACK']

/** 故事阶段的三道人工门，顺序与 workflow.dag 一致。 */
const STORY_GATES = [
  { key: 'story.outline', label: '故事大纲' },
  { key: 'story.episodes', label: '分集拆分' },
  { key: 'story.script', label: '剧本' },
]

const STATE_LABEL: Record<string, string> = {
  PENDING: '未开始',
  READY: '可跑',
  RUNNING: '运行中',
  SUCCEEDED: '已完成',
  WAITING_GATE: '等你确认',
}

function stateClass(state: string) {
  if (state === 'WAITING_GATE') return 'chip warn'
  if (state === 'SUCCEEDED') return 'chip ok'
  if (state === 'RUNNING') return 'chip info'
  return 'chip mute'
}

/**
 * 形象位。
 *
 * 只有 http(s) 或 /artifacts/ 才算真图：mock provider 给的是 mock://image/...，
 * 当成图片塞进 img 会是一个破图标，比空着更容易让人误判「出过图了」。
 */
function LookTile({ view, src, name }: { view: string; src?: string; name: string }) {
  const real = isRealImage(src)
  const label = VIEW_LABEL[view] ?? view

  if (real) {
    return (
      <img
        src={src}
        alt={`${name} ${label}`}
        style={{
          width: '100%',
          height: 118,
          objectFit: 'cover',
          borderRadius: 'var(--r-md)',
          border: '1px solid var(--line)',
          background: 'var(--surface-3)',
        }}
      />
    )
  }

  return (
    <div
      style={{
        height: 118,
        borderRadius: 'var(--r-md)',
        border: src ? '1px solid var(--line)' : '1px dashed var(--line-strong)',
        background: 'var(--surface-3)',
        display: 'grid',
        placeItems: 'center',
        textAlign: 'center',
      }}
    >
      <div>
        <div className="t-20" style={{ color: 'var(--text-3)' }}>{name.slice(0, 1)}</div>
        <div className="t-11">{label}·待出图</div>
      </div>
    </div>
  )
}

function DecisionChip({ c }: { c: StoryCharacter }) {
  const hasImage = Object.values(c.views ?? {}).some((v) => isRealImage(v))
  if (c.decision === 'APPROVE') return <span className="chip ok">形象已确认</span>
  if (c.decision === 'REVISE') return <span className="chip bad">已打回待重出</span>
  if (hasImage) return <span className="chip warn">待你审查</span>
  return <span className="chip mute">未出定妆图</span>
}

/**
 * 人物小传：角色设定自带的 want/wound/flaw 优先（现在每个角色都有）；
 * 老产物没有三项时，主角回退到故事前提里的三件套，配角只显示角色+外貌。
 * 数据都来自真产物，没有就显示「—」，不编小传。
 */
function Bio({ c, premise }: { c: StoryCharacter; premise: StoryPremise | null }) {
  const isProtagonist = premise?.protagonist?.name === c.name
  const fallback = isProtagonist ? premise?.protagonist : null
  const want = c.want || fallback?.want || ''
  const wound = c.wound || fallback?.wound || ''
  const flaw = c.flaw || fallback?.flaw || ''
  if (want || wound || flaw) {
    return (
      <div className="inset" style={{ marginTop: 'var(--s-2)' }}>
        <div className="t-11" style={{ color: 'var(--text-3)' }}>
          人物小传{isProtagonist ? ' · 主角' : ''}
        </div>
        <div className="t-12" style={{ marginTop: 4 }}>想要的：{want || '—'}</div>
        <div className="t-12">被什么伤过：{wound || '—'}</div>
        <div className="t-12">致命缺陷：{flaw || '—'}</div>
      </div>
    )
  }
  return (
    <div className="inset" style={{ marginTop: 'var(--s-2)' }}>
      <div className="t-11" style={{ color: 'var(--text-3)' }}>人物小传</div>
      <div className="t-12" style={{ marginTop: 4 }}>
        {c.role || '配角'} · {c.ageBand || '年龄未知'} · {c.look || '外貌待补'}
      </div>
    </div>
  )
}

function CharacterCard({ c, premiseProtagonist }: { c: StoryCharacter; premiseProtagonist: StoryPremise | null }) {
  return (
    <div className="inset" style={{ padding: 'var(--s-3)' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--s-2)' }}>
        <span className="t-13">{c.name}</span>
        {c.role ? <span className="chip mute">{c.role}</span> : null}
        <span style={{ marginLeft: 'auto' }}>
          <DecisionChip c={c} />
        </span>
      </div>
      <div className="t-11" style={{ fontFamily: 'var(--mono)', color: 'var(--text-3)' }}>
        {c.anchor}
        {c.source === 'cast' ? ' · 只有定妆图，未见文字设定' : ''}
      </div>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
          gap: 'var(--s-2)',
          margin: 'var(--s-3) 0',
        }}
      >
        {VIEW_ORDER.map((v) => (
          <LookTile key={v} view={v} src={c.views?.[v]} name={c.name} />
        ))}
      </div>

      <div className="t-12">外貌锚点：{c.look}</div>
      {c.ageBand ? <div className="t-11">年龄感：{c.ageBand}</div> : null}
      {c.locked && c.locked.length > 0 ? (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 'var(--s-2)' }}>
          {c.locked.map((f) => (
            <span key={f} className="chip mute">{f}</span>
          ))}
        </div>
      ) : null}
      {c.comment ? (
        <div className="t-11" style={{ marginTop: 'var(--s-2)', color: 'var(--text-2)' }}>
          打回意见：{c.comment}
        </div>
      ) : null}
      <Bio c={c} premise={premiseProtagonist} />
    </div>
  )
}

export default function StoryPage() {
  const { runNo = '' } = useParams()
  const [story, setStory] = useState<StoryView | null>(null)
  const [steps, setSteps] = useState<StepView[]>([])
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState('')

  const load = useCallback(async () => {
    if (!runNo) return
    try {
      const [s, d] = await Promise.all([api.story(runNo), api.detail(runNo)])
      setStory(s)
      setSteps(d.steps)
    } catch (e) {
      setStory(null)
      setMsg(`读取失败：${(e as Error).message}`)
    }
  }, [runNo])

  useEffect(() => {
    void load()
  }, [load])

  async function decide(stepKey: string, decision: 'APPROVE' | 'REVISE') {
    setBusy(stepKey)
    setMsg('')
    try {
      await api.decide(runNo, stepKey, decision, decision === 'APPROVE' ? '故事页确认' : '故事页打回')
      setMsg(decision === 'APPROVE' ? '已放行' : '已打回，等改写')
      await load()
    } catch (e) {
      setMsg(`操作失败：${(e as Error).message}`)
    } finally {
      setBusy('')
    }
  }

  const gateStep = (key: string) => steps.find((s) => s.stepKey === key)
  const waiting = STORY_GATES.map((g) => ({ gate: g, step: gateStep(g.key) })).find(
    (x) => x.step?.state === 'WAITING_GATE',
  )
  const characters = story?.characters ?? []
  const withImage = characters.filter((c) => Object.values(c.views ?? {}).some((v) => isRealImage(v))).length

  return (
    <PageShell
      eyebrow="STORY · 故事开发"
      title="故事与剧本"
      sub="梗概、分集大纲、角色设定。角色卡里的形象就是分镜资产阶段出的那份定妆图"
      active="STORY"
      right={
        story ? (
          <>
            <span className="chip ok">已读产物</span>
            <span className={withImage > 0 ? 'chip info' : 'chip mute'}>
              定妆图 {withImage}/{characters.length}
            </span>
          </>
        ) : (
          <span className="chip mute">未连数据</span>
        )
      }
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-3)' }}>
          <div className="t-16">本阶段 3 道门</div>
          <div className="t-12">故事大纲 → 分集拆分 → 剧本。每道门都要你点头才往下走。</div>
          {STORY_GATES.map((g) => {
            const st = gateStep(g.key)
            return (
              <div
                key={g.key}
                style={{ display: 'flex', alignItems: 'center', gap: 'var(--s-2)' }}
              >
                <span className="t-12">{g.label}</span>
                <span style={{ marginLeft: 'auto' }} className={stateClass(st?.state ?? 'PENDING')}>
                  {STATE_LABEL[st?.state ?? 'PENDING'] ?? st?.state}
                </span>
              </div>
            )
          })}
          {waiting ? (
            <>
              <div className="inset">
                <div className="t-11">当前停在</div>
                <div className="t-13">{waiting.gate.label}</div>
              </div>
              <button
                className="btn ok wide"
                disabled={busy === waiting.gate.key}
                onClick={() => void decide(waiting.gate.key, 'APPROVE')}
              >
                放行{waiting.gate.label}
              </button>
              <button
                className="btn bad wide"
                disabled={busy === waiting.gate.key}
                onClick={() => void decide(waiting.gate.key, 'REVISE')}
              >
                打回改写
              </button>
            </>
          ) : (
            <div className="t-11" style={{ color: 'var(--text-2)' }}>
              没有等你确认的门。跑完当前环节后这里才会出现放行按钮。
            </div>
          )}
          <div className="t-11" style={{ color: 'var(--text-3)' }}>
            形象不满意去「分镜资产」逐个确认或重出，这里只读。
          </div>
        </div>
      }
    >
      {!story ? (
        <div className="card">
          <div className="t-16">读不到这次运行的故事数据</div>
          <div className="t-12" style={{ color: 'var(--text-2)', marginTop: 'var(--s-2)' }}>
            {msg || '可能还没跑到故事阶段。先在工作台派发，跑出故事大纲后再回来看。'}
          </div>
        </div>
      ) : (
        <div style={{ display: 'grid', gap: 'var(--s-4)' }}>
          <div className="card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--s-2)' }}>
              <span className="t-16">一句话故事</span>
              {story.premise?.genre ? <span className="chip mute">{story.premise.genre}</span> : null}
              {story.premise?.tone ? <span className="chip mute">{story.premise.tone}</span> : null}
            </div>
            {story.premise?.logline ? (
              <div className="t-13" style={{ color: 'var(--text-2)', marginTop: 'var(--s-2)' }}>
                {story.premise.logline}
              </div>
            ) : (
              <div className="t-12" style={{ color: 'var(--text-3)', marginTop: 'var(--s-2)' }}>
                还没跑到故事前提。
              </div>
            )}

            {story.premise?.protagonist?.name ? (
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
                  gap: 'var(--s-3)',
                  marginTop: 'var(--s-4)',
                }}
              >
                {[
                  ['他想要的', story.premise.protagonist.want],
                  ['他被什么伤过', story.premise.protagonist.wound],
                  ['致命缺陷', story.premise.protagonist.flaw],
                ].map(([k, v]) => (
                  <div key={k as string} className="inset">
                    <div className="t-11">{k}</div>
                    <div className="t-12">{v || '—'}</div>
                  </div>
                ))}
              </div>
            ) : null}

            {story.premise?.dilemma || story.premise?.twist ? (
              <div style={{ display: 'grid', gap: 'var(--s-2)', marginTop: 'var(--s-4)' }}>
                {story.premise?.dilemma ? (
                  <div className="t-12">
                    <span style={{ color: 'var(--text-3)' }}>困境：</span>
                    {story.premise.dilemma}
                  </div>
                ) : null}
                {story.premise?.twist ? (
                  <div className="t-12">
                    <span style={{ color: 'var(--text-3)' }}>反转：</span>
                    {story.premise.twist}
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>

          <div className="card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--s-2)', marginBottom: 'var(--s-3)' }}>
              <span className="t-16">目标时长与规格</span>
              {story.positioning ? <span className="chip ok">已读定位产物</span> : <span className="chip mute">还没跑到市场定位</span>}
            </div>
            {story.positioning ? (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 'var(--s-3)' }}>
                {(() => {
                  const spec = story.positioning.formatSpec
                  const totalMin = Math.round(spec.episodeMinutes * story.episodes.length * 10) / 10
                  return [
                    ['画幅', spec.aspectRatio],
                    ['单集时长', `${spec.episodeMinutes} 分钟`],
                    ['单集镜头数', spec.shotCountRange],
                    ['目标总时长', story.episodes.length > 0 ? `约 ${totalMin} 分钟（${story.episodes.length} 集）` : '待分集'],
                  ].map(([k, v]) => (
                    <div key={k as string} className="inset">
                      <div className="t-11">{k}</div>
                      <div className="t-13">{v}</div>
                    </div>
                  ))
                })()}
              </div>
            ) : (
              <div className="t-12" style={{ color: 'var(--text-3)' }}>
                目标时长来自市场定位产物（单集分钟 × 集数）。跑完市场阶段后这里显示规格。
              </div>
            )}
          </div>

          <div className="card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--s-2)', marginBottom: 'var(--s-3)' }}>
              <span className="t-16">分集大纲</span>
              <span className="chip mute">{story.episodes.length} 集已出</span>
            </div>
            {story.episodes.length === 0 ? (
              <div className="t-12" style={{ color: 'var(--text-3)' }}>还没跑到分集拆分。</div>
            ) : (
              <div className="shots">
                <div
                  className="row head"
                  style={{ gridTemplateColumns: '40px minmax(0,0.9fr) minmax(0,1.3fr) minmax(0,1.1fr)' }}
                >
                  <span>集</span><span>标题</span><span>转折</span><span>结尾钩子</span>
                </div>
                {story.episodes.map((e) => (
                  <div
                    key={e.no}
                    className="row"
                    style={{ gridTemplateColumns: '40px minmax(0,0.9fr) minmax(0,1.3fr) minmax(0,1.1fr)' }}
                  >
                    <span className="t-11">{e.no}</span>
                    <span className="t-13">{e.title}</span>
                    <span className="t-12">{e.turn}</span>
                    <span className="t-12" style={{ color: 'var(--text-2)' }}>{e.hook}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--s-2)', marginBottom: 'var(--s-3)' }}>
              <span className="t-16">角色设定</span>
              <span className="chip mute">{characters.length} 个角色</span>
              {story.castAvailable ? (
                <span style={{ marginLeft: 'auto' }} className={story.approved === story.total ? 'chip ok' : 'chip warn'}>
                  形象已确认 {story.approved}/{story.total}
                </span>
              ) : null}
            </div>
            {characters.length === 0 ? (
              <div className="t-12" style={{ color: 'var(--text-3)' }}>还没跑到角色设定。</div>
            ) : (
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 'var(--s-3)' }}>
                {characters.map((c) => (
                  <CharacterCard key={c.anchor} c={c} premiseProtagonist={story.premise} />
                ))}
              </div>
            )}
          </div>

          {msg ? (
            <div className="t-11" style={{ color: 'var(--text-2)' }}>{msg}</div>
          ) : null}
        </div>
      )}
    </PageShell>
  )
}
