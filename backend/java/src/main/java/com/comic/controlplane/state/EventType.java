package com.comic.controlplane.state;

/**
 * 事件类型：只追加进 wf_event，按 seq_no 回放可还原任意时刻状态。
 * 前 5 类来自原资料；READY、GATE_APPROVE、GATE_REVISE 是为「状态只能由事件推进」补的。
 */
public enum EventType {
    READY,           // 前置依赖完成，环节变为可执行
    DISPATCH,        // 派发
    SUCCEED,         // 成功
    INSUFFICIENT,    // 证据不足，重试
    RETRY,           // 重试
    REVISION_CAP,    // 修订用尽，转人工
    RECOVER,         // 上次派发没回执（进程被杀），重新捡回执行
    GATE_APPROVE,    // 人工确认放行
    GATE_REVISE,     // 人工打回，附意见
    ASSET_APPROVE,   // 单个角色外观审查通过
    ASSET_REVISE,    // 单个角色外观不满意，附意见
    BUDGET_RESERVE,  // 派发前预占积分
    BUDGET_COMMIT,   // 成功后按实扣结算
    BUDGET_RELEASE,  // 失败/只报价，释放预占
    BUDGET_BRAKED,   // 余额不足，刹车
    BUDGET_TOPUP,    // 人工调高上限，解除刹车
    LLM_USAGE        // 文本模型用量（token 明细，第二期记账）
}
