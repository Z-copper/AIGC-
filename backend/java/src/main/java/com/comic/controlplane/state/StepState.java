package com.comic.controlplane.state;

/**
 * 步骤 7 态。状态只能由事件推进，业务代码不准直接改。
 */
public enum StepState {
    PENDING,        // 未就绪（有前置依赖未完成）
    READY,          // 就绪可派发
    RUNNING,        // 已派发，Agent 执行中
    WAITING_GATE,   // 人工门等待确认
    SUCCEEDED,      // 成功
    FAILED,         // 失败（可重试）
    ESCALATED       // 修订用尽，转人工
}
