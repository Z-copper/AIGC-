/** 控制面 API 封装。统一返回 {code,msg,data}，这里只把 data 拆出来抛给页面。 */

export type ApiEnvelope<T> = { code: number; msg: string; data: T }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  const body = (await res.json()) as ApiEnvelope<T>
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
