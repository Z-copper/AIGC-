/**
 * 产物渲染器：把 agent 产物的 JSON 渲染成人能读的样子。
 * 对象 → 键值对；数组 → 列表；长字符串 → 段落；带 _meta 时先展示。
 * 不做每环节定制——保持通用，各环节产物结构由契约保证。
 */

function label(key: string): string {
  const map: Record<string, string> = {
    subgenre: '题材',
    subgenreMatch: '市面题材映射',
    marketKeywords: '对标关键词',
    coreConflict: '核心冲突',
    protagonist: '主角',
    targetReader: '目标读者',
    hookLines: '开头钩子',
    logline: '一句话卖点',
    genre: '题材',
    dilemma: '困境',
    twist: '最大反转',
    tone: '基调',
    name: '名字',
    want: '想要的',
    wound: '伤过他的',
    flaw: '致命缺陷',
    heatLevel: '热度',
    windowMonths: '观察窗（月）',
    trends: '趋势',
    evidence: '依据',
    implication: '对本作意味着',
    comparables: '对标作品',
    title: '作品',
    platform: '平台',
    why: '可借什么',
    gap: '缺口',
    audience: '受众',
    sellingPoints: '卖点',
    point: '卖点',
    proof: '证据',
    painPoints: '未被满足的点',
    positioning: '定位',
    differentiation: '差异化',
    formatSpec: '规格',
    aspectRatio: '画幅',
    episodeMinutes: '单集分钟',
    shotCountRange: '镜数区间',
    riskNotes: '风险',
    risks: '风险',
    summary: '摘要',
    verdict: '结论',
    score: '评分',
    issues: '问题',
    strengths: '写得好的地方',
    aspect: '维度',
    issue: '问题描述',
    suggestion: '怎么改',
    want: '想要的',
    wound: '被什么伤过',
    flaw: '致命缺陷',
    ageBand: '年龄段',
    gender: '性别倾向',
    tierCity: '城市层级',
    consumptionHabit: '消费习惯',
    no: '第几集',
    episodeNo: '第几集',
    acts: '幕',
    turningPoint: '转折',
    shots: '镜头',
    size: '景别',
    durationSec: '秒数',
    action: '动作',
    cameraMove: '运镜',
    cameraReason: '运镜动机',
    transition: '转场',
    anchor: '锚点',
    look: '外貌',
    locked: '锁定特征',
    role: '定位',
    characters: '角色',
    props: '道具',
    scenes: '场景',
    estimateCredit: '预估积分',
    budgetCredit: '预算上限',
    clips: '镜头片段',
    shotNo: '镜头号',
    provider: '服务商',
    credit: '积分',
  }
  return map[key] ?? key
}

function Value({ v }: { v: unknown }) {
  if (v === null || v === undefined || v === '') return <span className="t-11" style={{ color: 'var(--text-3)' }}>—</span>
  if (typeof v === 'boolean') return <span className="t-13">{v ? '是' : '否'}</span>
  if (typeof v === 'number') return <span className="t-13">{v}</span>
  if (typeof v === 'string') {
    return <div className="t-13" style={{ whiteSpace: 'pre-wrap' }}>{v}</div>
  }
  if (Array.isArray(v)) {
    return (
      <div style={{ display: 'grid', gap: 4 }}>
        {v.map((item, i) => (
          <div key={i} className="inset" style={{ padding: 'var(--s-2) var(--s-3)' }}>
            <Value v={item} />
          </div>
        ))}
      </div>
    )
  }
  // 嵌套对象
  const obj = v as Record<string, unknown>
  return (
    <div style={{ display: 'grid', gap: 6 }}>
      {Object.entries(obj)
        .filter(([k]) => k !== '_meta')
        .map(([k, val]) => (
          <div key={k} style={{ display: 'grid', gridTemplateColumns: '110px minmax(0,1fr)', gap: 'var(--s-2)' }}>
            <div className="t-11" style={{ color: 'var(--text-3)', paddingTop: 2 }}>{label(k)}</div>
            <Value v={val} />
          </div>
        ))}
    </div>
  )
}

export default function PayloadView({ payload }: { payload: unknown }) {
  if (payload === null || payload === undefined) {
    return <div className="t-12" style={{ color: 'var(--text-3)' }}>产物为空</div>
  }
  const obj = payload as Record<string, unknown>
  const meta = obj._meta as Record<string, unknown> | undefined
  return (
    <div style={{ display: 'grid', gap: 'var(--s-3)' }}>
      {meta ? (
        <div className="t-11" style={{ color: 'var(--text-3)', display: 'flex', gap: 'var(--s-3)', flexWrap: 'wrap' }}>
          {meta.model ? <span>模型 {String(meta.model)}</span> : null}
          {typeof meta.tokensUsed === 'number' ? <span>token {meta.tokensUsed}</span> : null}
          {typeof meta.elapsedMs === 'number' ? <span>耗时 {(meta.elapsedMs / 1000).toFixed(1)}s</span> : null}
          {meta.degraded ? <span style={{ color: 'var(--warn)' }}>降级：{JSON.stringify(meta.degraded)}</span> : null}
        </div>
      ) : null}
      <Value v={payload} />
    </div>
  )
}
