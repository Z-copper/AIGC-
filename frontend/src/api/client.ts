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

export const api = {
  createRun: (body: { stage?: string; projectId?: number; budgetCredit?: number }) =>
    request<RunDetail>('/api/runs', { method: 'POST', body: JSON.stringify(body) }),

  dispatch: (runNo: string) =>
    request<{ runNo: string; status: string; dispatched: number; next: string }>(
      `/api/runs/${runNo}/dispatch`,
      { method: 'POST' },
    ),

  detail: (runNo: string) => request<RunDetail>(`/api/runs/${runNo}`),

  timeline: (runNo: string, fromSeq = 0) =>
    request<{ events: TimelineEvent[] }>(`/api/runs/${runNo}/timeline?fromSeq=${fromSeq}`),

  decide: (runNo: string, stepKey: string, decision: 'APPROVE' | 'REVISE', comment = '') =>
    request<StepView>(`/api/runs/${runNo}/gates/${stepKey}/decision`, {
      method: 'POST',
      body: JSON.stringify({ decision, comment }),
    }),
}
