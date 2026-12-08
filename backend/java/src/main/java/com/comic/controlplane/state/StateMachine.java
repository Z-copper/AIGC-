package com.comic.controlplane.state;

/**
 * 7 态状态机。纯函数，不碰数据库；调用方负责在同一事务里落事件与状态。
 *
 * 主路径：PENDING → READY → RUNNING → SUCCEEDED（人工门则停在 WAITING_GATE 等确认）
 * 回环：打回／证据不足 → READY（修订号 +1）；修订用尽 → ESCALATED；失败 → FAILED，重试回 READY
 */
public final class StateMachine {

    private StateMachine() {
    }

    /** 结果信封走进来之后的状态。 */
    public record AfterResult(StepState state, int revisionNo, EventType event) {
    }

    /** 人工门决策之后的状态。 */
    public record AfterGate(StepState state, int revisionNo, EventType event) {
    }

    public static StepState afterDispatch() {
        return StepState.RUNNING;
    }

    /**
     * @param gate       该环节是否是人工门
     * @param status     结果信封里的状态：ok / insufficient_evidence / failed
     * @param revisionNo 当前修订轮次
     * @param maxRounds  允许的最大修订轮次
     */
    public static AfterResult afterResult(boolean gate, String status, int revisionNo, int maxRounds) {
        switch (status) {
            case "ok":
                if (gate) {
                    return new AfterResult(StepState.WAITING_GATE, revisionNo, EventType.SUCCEED);
                }
                return new AfterResult(StepState.SUCCEEDED, revisionNo, EventType.SUCCEED);

            case "insufficient_evidence":
                if (revisionNo >= maxRounds) {
                    return new AfterResult(StepState.ESCALATED, revisionNo, EventType.REVISION_CAP);
                }
                return new AfterResult(StepState.READY, revisionNo + 1, EventType.INSUFFICIENT);

            case "failed":
            default:
                if (revisionNo >= maxRounds) {
                    return new AfterResult(StepState.ESCALATED, revisionNo, EventType.REVISION_CAP);
                }
                return new AfterResult(StepState.FAILED, revisionNo, EventType.RETRY);
        }
    }

    /**
     * @param decision APPROVE 放行 / REVISE 打回
     */
    public static AfterGate afterGateDecision(String decision, int revisionNo, int maxRounds) {
        if ("APPROVE".equalsIgnoreCase(decision)) {
            return new AfterGate(StepState.SUCCEEDED, revisionNo, EventType.GATE_APPROVE);
        }
        if ("REVISE".equalsIgnoreCase(decision)) {
            if (revisionNo >= maxRounds) {
                return new AfterGate(StepState.ESCALATED, revisionNo, EventType.REVISION_CAP);
            }
            return new AfterGate(StepState.READY, revisionNo + 1, EventType.GATE_REVISE);
        }
        throw new IllegalArgumentException("decision 只能是 APPROVE 或 REVISE");
    }
}
