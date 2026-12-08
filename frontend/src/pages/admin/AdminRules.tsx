import PageShell from '../../components/PageShell'

const BLOCKS = [
  { name: 'shot-one-action', priority: 10, types: 'board.storyboard / board.revise', hits: 214 },
  { name: 'shot-duration-budget', priority: 15, types: 'board.timing / board.storyboard', hits: 187 },
  { name: 'camera-motivation', priority: 20, types: 'board.storyboard / board.revise', hits: 143 },
]

const JUDGES = [
  { id: 'shot.duration_range', desc: '单镜时长 3–15 秒', fails: 12 },
  { id: 'shot.one_action', desc: '一镜只写一个可拍动作', fails: 5 },
  { id: 'shot.camera_motivation', desc: '写运镜必须给动机', fails: 9 },
  { id: 'asset.anchor_required', desc: '角色必须有锚点', fails: 0 },
  { id: 'market.comparables', desc: '对标作品至少 2 个', fails: 3 },
  { id: 'story.episode_turn', desc: '每集必须有转折', fails: 4 },
  { id: 'media.budget_ceiling', desc: '预估不得超预算上限', fails: 0 },
]

export default function AdminRules() {
  return (
    <PageShell
      eyebrow="OPS · 规则与判据"
      title="规则块与判据"
      sub="规则块按优先级塞进提示词，超预算整块丢弃；判据能机判的先行"
      right={<span className="chip info">3 块规则 · 7 条判据</span>}
    >
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 'var(--s-5)' }}>
        <div>
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>规则块（skills/L1）</div>
          <div className="shots">
            <div className="row head" style={{ gridTemplateColumns: 'minmax(0,1fr) 56px 60px' }}>
              <span>块名</span><span>优先级</span><span>命中</span>
            </div>
            {BLOCKS.map((b) => (
              <div key={b.name} className="row" style={{ gridTemplateColumns: 'minmax(0,1fr) 56px 60px' }}>
                <span>
                  <span className="t-13">{b.name}</span>
                  <span className="t-11" style={{ display: 'block' }}>{b.types}</span>
                </span>
                <span className="t-12">{b.priority}</span>
                <span className="t-12">{b.hits}</span>
              </div>
            ))}
          </div>
          <div className="t-11" style={{ marginTop: 'var(--s-3)' }}>
            装配时按优先级从低到高塞进提示词，超预算就整块丢弃并记装配日志，不做半块截断。
          </div>
        </div>

        <div>
          <div className="t-16" style={{ marginBottom: 'var(--s-3)' }}>判据</div>
          <div className="shots">
            <div className="row head" style={{ gridTemplateColumns: 'minmax(0,1fr) 60px' }}>
              <span>判据</span><span>近期失败</span>
            </div>
            {JUDGES.map((j) => (
              <div key={j.id} className="row" style={{ gridTemplateColumns: 'minmax(0,1fr) 60px' }}>
                <span>
                  <span className="t-12" style={{ fontFamily: 'var(--mono)' }}>{j.id}</span>
                  <span className="t-11" style={{ display: 'block' }}>{j.desc}</span>
                </span>
                <span className={j.fails > 5 ? 'chip bad' : 'chip mute'} style={{ justifySelf: 'start' }}>{j.fails}</span>
              </div>
            ))}
          </div>
          <div className="t-11" style={{ marginTop: 'var(--s-3)' }}>
            第一期只落了 7 条可机判的；原资料的 138 条在第二期补齐。
          </div>
        </div>
      </div>
    </PageShell>
  )
}
