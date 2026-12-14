/** 控制面 API 封装。统一返回 {code,msg,data}，这里只把 data 拆出来抛给页面。 */

export type ApiEnvelope<T> = { code: number; msg: string; data: T }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  })
  const body = (await res.json().catch(() => null)) as ApiEnvelope<T> | null
  if (!res.ok) throw new Error(body?.msg || `${res.status} ${res.statusText}`)
  if (!body) throw new Error('服务器返回了无效的响应')
  if (body.code !== 0) throw new Error(body.msg)
  return body.data
}

export type StepView = {
  stepKey: string
  label: string
  state: string
  isGate: boolean
  revisionNo: number
}

export type RunDetail = {
  runNo: string
  projectId: number
  stage: string
  status: string
  budgetCredit: number
  spentCredit: number
  gates: number
  steps: StepView[]
  artifacts?: { stepKey: string; type: string; refUri: string }[]
}

export type TimelineEvent = {
  seq: number
  step: string
  type: string
  taskId: string
  fp: string | null
  remark: string | null
}

export type CastMember = {
  anchor: string
  name: string
  look: string
  views: Record<string, string>
  decision: 'APPROVE' | 'REVISE' | 'PENDING'
  comment: string
  reviewedAt: string
}

export type CastView = {
  runNo: string
  gateState: string
  revisionNo: number
  approved: number
  total: number
  canApprove: boolean
  members: CastMember[]
}

/** 故事阶段。角色既能来自文字设定，也能来自定妆图，两边按 anchor 并在一起。 */
export type StoryCharacter = {
  anchor: string
  name: string
  role?: string
  look: string
  ageBand?: string
  /** 人物内核三项（story.characters 产出；老产物没有） */
  want?: string
  wound?: string
  flaw?: string
  /** 出图时不许变的特征 */
  locked?: string[]
  /** story=文字设定里有；cast=只有定妆图见过，没见过文字 */
  source: 'story' | 'cast'
  decision: 'APPROVE' | 'REVISE' | 'PENDING' | 'NONE'
  comment: string
  /** 正/侧/背。真图是 http(s)，mock 是 mock:// —— 页面必须区分，不能把 mock 当图显示 */
  views: Record<string, string>
}

export type StoryPremise = {
  logline?: string
  genre?: string
  dilemma?: string
  twist?: string
  tone?: string
  protagonist?: { name?: string; want?: string; wound?: string; flaw?: string }
}

export type StoryEpisode = {
  no: number
  title: string
  summary: string
  turn: string
  hook: string
}

export type PositioningView = {
  positioning: string
  differentiation: string
  formatSpec: {
    aspectRatio: string
    episodeMinutes: number
    shotCountRange: string
  }
  riskNotes?: string[]
}

export type StoryView = {
  runNo: string
  /** 三个文本产物是否有真的存在。false 时页面显示「还没跑到」而不是空表 */
  live: boolean
  premise: StoryPremise | null
  episodes: StoryEpisode[]
  characters: StoryCharacter[]
  /** market.positioning 产物：目标时长=单集分钟×集数，没跑到该环节时为 null */
  positioning: PositioningView | null
  approved: number
  total: number
  castAvailable: boolean
}

export type BoardShot = {
  no: number
  size: string
  durationSec: number
  action: string
  cameraMove: string
  cameraReason: string
  transition: string
  anchor: string
  aiFlag: boolean
}

export type BoardView = {
  runNo: string
  live: boolean
  episodeNo?: number
  shots?: BoardShot[]
  shotCount?: number
  totalDurationSec?: number
  characters?: { name: string; anchor: string }[]
}

export type MediaClip = {
  shotNo: number
  provider: string
  durationSec: number
  credit: number
}

export type MediaView = {
  runNo: string
  live: boolean
  clips?: MediaClip[]
  estimateCredit?: number
  budgetCredit?: number
  totalCredit?: number
}

export type PackageFile = {
  name: string
  kind: 'image' | 'video' | 'data' | 'other'
  aiGenerated: boolean
  sizeBytes: number
}

export type PackageView = {
  runNo: string
  live: boolean
  files?: PackageFile[]
}

/** 市场分析读模型。每块独立存在，缺哪块哪块为 null——页面显示「还没跑到」。 */
export type MarketTopicView = {
  subgenre: string
  coreConflict: string
  protagonist: string
  targetReader: string
  hookLines: string[]
  /** 自定义题材才有：映射到市面哪几类题材族、竞争烈度、差异化空间 */
  subgenreMatch: string
  /** 自定义题材才有：可在内容平台搜到对标题材的关键词 */
  marketKeywords: string[]
}

export type MarketView = {
  runNo: string
  topic: MarketTopicView | null
  trend: {
    genre: string
    heatLevel: string
    windowMonths: number
    trends: { name: string; evidence: string; implication: string }[]
  } | null
  competitor: {
    comparables: { title: string; platform: string; heatLevel: string; why: string; gap: string }[]
  } | null
  positioning: {
    positioning: string
    differentiation: string
    formatSpec: { aspectRatio: string; episodeMinutes: number; shotCountRange: string }
    riskNotes: string[]
  } | null
  report: {
    summary: string
    verdict: string
    comparables: { title: string; platform: string; heatLevel: string; why: string; gap: string }[]
    audience: { ageBand: string; gender: string; tierCity: string; consumptionHabit: string }
    positioning: string
    risks: string[]
  } | null
}

export type BudgetView = {
  limit: number
  reserved: number
  actual: number
  /** 文本模型累计 token。积分是业务计价单位，token 是真实用量，分开记 */
  llmTokens?: number
  brake: string
}

/** 项目卡片：项目配置 + 它最新那次运行的进度与花费（后端拼好，前端不推算） */
export type ProjectView = {
  id: number
  name: string
  topic: string
  genre: string
  artStyle: string
  episodeCount: number
  budgetPerEpisode: number
  coverRef: string
  displayStatus: '草稿' | '制作中' | '已完成'
  runNo: string
  stage: string
  runStatus: string
  stepsDone: number
  stepsTotal: number
  spentCredit: number
  budgetCredit: number
  updated: string
}

// ---------- 管理端治理视图 ----------
// 每个都同时带回 count（实际）和 targetCount（文档口径的目标）。
// 一起返回是为了让页面直接显示「17 / 138」，而不是在页面里硬编码目标值。

export type WorkflowNode = {
  stepKey: string
  label: string
  dependsOn: string[]
  gate: boolean
  credit: number
}

export type WorkflowStage = {
  stage: string
  label: string
  nodes: WorkflowNode[]
  gates: number
  credits: number
}

export type WorkflowData = {
  stages: WorkflowStage[]
  totalNodes: number
  totalGates: number
  totalCredits: number
}

export type SkillBlock = {
  blockCode: string
  name: string
  domain: string
  priority: number
  taskTypes: string[]
  source: string
  license: string
  appliesTo: string
  invalidWhen: string
  charLen: number
}

export type SkillBlockData = {
  blocks: SkillBlock[]
  count: number
  targetCount: number
  byDomain: Record<string, number>
}

export type JudgeRule = {
  ruleCode: string
  scope: string
  severity: string
  incidentRef: string | null
  fixHint: string | null
}

export type JudgeRuleData = {
  rules: JudgeRule[]
  count: number
  targetCount: number
  byScope: Record<string, number>
}

/** 评测套件（一个环节/一个阶段一套） */
export type EvalSuiteRow = {
  suiteCode: string
  agentName: string
  caseCount: number
  dev: number
  holdout: number
  pos: number
  neg: number
}

/** 一次评测运行。没跑过时列表为空，页面显示「还没跑过」，不编通过率 */
export type EvalRunRow = {
  split: string
  model: string
  passRate: number | null
  createTime: string
}

export type EvalData = {
  suites: EvalSuiteRow[]
  totalCases: number
  dev: number
  holdout: number
  pos: number
  neg: number
  runs: EvalRunRow[]
}

export type ReconcileRow = {
  runNo: string
  stage: string
  status: string
  estTotal: number
  actualTotal: number
  diff: number
  diffDetail: string | null
  createTime: string
}

export type ReconcileData = {
  records: ReconcileRow[]
  count: number
  totalEst: number
  totalActual: number
  totalDiff: number
}

export type AuditRun = {
  id: number
  runNo: string
  stage: string
  status: string
  budgetCredit: number
  spentCredit: number
  stepsTotal: number
  failedSteps: number
  escalatedSteps: number
  revisedSteps: number
  createTime: string
}

export type AuditData = { runs: AuditRun[]; count: number }

export type AuditDetail = {
  runNo: string
  faults: { stepKey: string; state: string; revisionNo: number; gate: boolean }[]
}

export const api = {
  workflow: () => request<WorkflowData>('/api/admin/workflow'),
  skillBlocks: () => request<SkillBlockData>('/api/admin/skill-blocks'),
  judgeRules: () => request<JudgeRuleData>('/api/admin/judge-rules'),
  evals: () => request<EvalData>('/api/admin/evals'),
  reconcile: (limit = 100) => request<ReconcileData>(`/api/admin/reconcile?limit=${limit}`),
  audit: (limit = 50) => request<AuditData>(`/api/admin/audit?limit=${limit}`),
  auditDetail: (runNo: string) => request<AuditDetail>(`/api/admin/audit/${runNo}`),

  projects: () => request<ProjectView[]>('/api/projects'),
  createProject: (body: {
    name: string
    topic: string
    genre?: string
    artStyle?: string
    episodeCount?: number
    budgetPerEpisode?: number
  }) => request<ProjectView>('/api/projects', { method: 'POST', body: JSON.stringify(body) }),

  createRun: (body: { stage?: string; projectId?: number; budgetCredit?: number }) =>
    request<RunDetail>('/api/runs', { method: 'POST', body: JSON.stringify(body) }),

  dispatch: (runNo: string) =>
    request<{ runNo: string; queued: boolean; hint: string }>(`/api/runs/${runNo}/dispatch`, {
      method: 'POST',
    }),

  detail: (runNo: string) => request<RunDetail>(`/api/runs/${runNo}`),

  timeline: (runNo: string, fromSeq = 0) =>
    request<{ events: TimelineEvent[] }>(`/api/runs/${runNo}/timeline?fromSeq=${fromSeq}`),

  decide: (runNo: string, stepKey: string, decision: 'APPROVE' | 'REVISE', comment = '') =>
    request<StepView>(`/api/runs/${runNo}/gates/${stepKey}/decision`, {
      method: 'POST',
      body: JSON.stringify({ decision, comment }),
    }),

  /** 人物外观审查：出完定妆图后逐个角色确认 */
  cast: (runNo: string) => request<CastView>(`/api/runs/${runNo}/cast`),

  story: (runNo: string) => request<StoryView>(`/api/runs/${runNo}/story`),
  board: (runNo: string) => request<BoardView>(`/api/runs/${runNo}/board`),
  mediaView: (runNo: string) => request<MediaView>(`/api/runs/${runNo}/media`),
  packageView: (runNo: string) => request<PackageView>(`/api/runs/${runNo}/package`),
  marketView: (runNo: string) => request<MarketView>(`/api/runs/${runNo}/market`),

  /** 单环节产物原文（创作工坊「查看产物」）。found=false 表示还没跑到。 */
  artifact: (runNo: string, stepKey: string) =>
    request<{ runNo: string; stepKey: string; found: boolean; payload?: unknown }>(
      `/api/runs/${runNo}/artifacts/${stepKey}`,
    ),

  budget: (runNo: string) => request<BudgetView>(`/api/runs/${runNo}/budget`),

  raiseBudget: (runNo: string, limitCredit: number) =>
    request<BudgetView>(`/api/runs/${runNo}/budget`, {
      method: 'POST',
      body: JSON.stringify({ limitCredit }),
    }),

  reviewCast: (runNo: string, anchor: string, decision: 'APPROVE' | 'REVISE', comment = '') =>
    request<CastView>(`/api/runs/${runNo}/cast/${encodeURIComponent(anchor)}/review`, {
      method: 'POST',
      body: JSON.stringify({ decision, comment }),
    }),
}
