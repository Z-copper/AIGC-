/** 四阶段与环节口径，与 control-plane/src/main/resources/workflow.dag 一一对应。 */

export type StageKey = 'MARKET' | 'STORY' | 'BOARD' | 'MEDIA'

export type StageDef = {
  key: StageKey
  label: string
  route: string
  steps: number
  gates: number
}

export const STAGES: StageDef[] = [
  { key: 'MARKET', label: '市场分析', route: 'market', steps: 6, gates: 1 },
  { key: 'STORY', label: '故事开发', route: 'story', steps: 8, gates: 3 },
  { key: 'BOARD', label: '分镜资产', route: 'board', steps: 9, gates: 2 },
  { key: 'MEDIA', label: '媒体生成', route: 'media', steps: 11, gates: 3 },
]

export const TOTAL_STEPS = STAGES.reduce((n, s) => n + s.steps, 0)
export const TOTAL_GATES = STAGES.reduce((n, s) => n + s.gates, 0)

export const STATE_LABEL: Record<string, string> = {
  PENDING: '未开始',
  READY: '待派发',
  RUNNING: '进行中',
  WAITING_GATE: '等你确认',
  SUCCEEDED: '已完成',
  FAILED: '失败',
  ESCALATED: '转人工',
}

export function stateChip(state: string): string {
  if (state === 'SUCCEEDED') return 'ok'
  if (state === 'WAITING_GATE') return 'warn'
  if (state === 'FAILED' || state === 'ESCALATED') return 'bad'
  if (state === 'RUNNING' || state === 'READY') return 'info'
  return 'mute'
}
