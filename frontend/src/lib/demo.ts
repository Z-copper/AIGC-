import type { RunDetail, TimelineEvent } from '../api/client'
import { TOTAL_GATES, TOTAL_STEPS } from './constants'

/** 占位数据：没有真实运行号时页面照常可看（第一期骨架要能演示）。 */
export const DEMO_RUN: RunDetail = {
  runNo: 'R20261208-0001',
  stage: 'BOARD',
  status: 'WAITING_GATE',
  budgetCredit: 600,
  spentCredit: 246,
  gates: 1,
  steps: [
    { stepKey: 'board.assets', label: '登记角色场景道具', state: 'SUCCEEDED', isGate: false, revisionNo: 0 },
    { stepKey: 'board.anchor-check', label: '锚点引用校验', state: 'SUCCEEDED', isGate: false, revisionNo: 0 },
    { stepKey: 'board.refimage', label: '角色三视图', state: 'SUCCEEDED', isGate: true, revisionNo: 0 },
    { stepKey: 'board.storyboard', label: '分镜稿', state: 'WAITING_GATE', isGate: true, revisionNo: 1 },
    { stepKey: 'board.timing', label: '时长排布', state: 'PENDING', isGate: false, revisionNo: 0 },
    { stepKey: 'board.judge', label: '分镜判据检查', state: 'PENDING', isGate: false, revisionNo: 0 },
  ],
}

export const DEMO_TIMELINE: TimelineEvent[] = [
  { seq: 41, step: 'board.storyboard', type: 'DISPATCH', taskId: 't-9f31c2', fp: null, remark: null },
  { seq: 42, step: 'board.storyboard', type: 'SUCCEED', taskId: 't-9f31c2', fp: '9b57c26c', remark: '判据 3/4 通过' },
  { seq: 43, step: 'board.storyboard', type: 'RETRY', taskId: 't-9f31c2', fp: null, remark: '打回：2 镜时长越界' },
  { seq: 44, step: 'board.storyboard', type: 'GATE_READY', taskId: 'sys-board.storyboard-1', fp: null, remark: null },
]

export const DEMO_SHOTS = [
  { no: 1, size: 'MEDIUM', sec: 4, action: '主角推门进店', hasImage: true, hasVideo: true, bad: false },
  { no: 2, size: 'CLOSE UP', sec: 4, action: '眼神扫过货架', hasImage: true, hasVideo: false, bad: true, why: '时长 2s 低于下限 3s；运镜「推」缺动机' },
  { no: 3, size: 'WIDE', sec: 5, action: '全景交代空间', hasImage: true, hasVideo: true, bad: false },
  { no: 4, size: 'OVER SHOULDER', sec: 7, action: '越肩看货架深处', hasImage: true, hasVideo: false, bad: false },
  { no: 5, size: 'EXTREME CU', sec: 3, action: '瞳孔收缩', hasImage: true, hasVideo: true, bad: false },
  { no: 6, size: 'WIDE', sec: 6, action: '转身离开', hasImage: false, hasVideo: false, bad: false },
]

export const DEMO_COST = [
  { channel: '文生图 IMAGE', unit: '镜', qty: 14, credit: 28 },
  { channel: '图生视频 VIDEO', unit: '秒', qty: 56, credit: 448 },
  { channel: '配音 AUDIO', unit: '秒', qty: 56, credit: 56 },
  { channel: '剪辑 EDIT', unit: '镜', qty: 14, credit: 14 },
]

export const DEMO_STATS = {
  totalSteps: TOTAL_STEPS,
  totalGates: TOTAL_GATES,
  images: 12,
  videos: 8,
  judgePassed: 131,
  judgeTotal: 138,
}
