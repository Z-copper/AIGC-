package com.comic.controlplane.envelope;

import java.util.List;
import java.util.Map;

/**
 * 任务信封：Java 控制面派发给 Python agent-runtime 的任务契约。
 * 稳定的 taskId + idempotencyKey 保证重复投递不重复扣费。
 */
public record TaskEnvelope(
        String taskId,                 // 稳定任务ID
        String idempotencyKey,         // 幂等键：hash(runNo + stepKey + revisionNo + 上游指纹)
        String taskType,               // 任务类型 = DAG 节点 stepKey
        String runNo,
        int revisionNo,                // 修订轮次 0~2
        List<ArtifactRef> upstreamRefs,// 上游产物引用（不传正文）
        int budgetCredit,              // 本次任务预算
        String humanComment,           // 人工意见（打回修订时回传给 Agent）
        Map<String, String> variables  // 环节输入（选题/题材/画风/集数），提示词用
) {
    public static TaskEnvelope of(String taskId, String idempotencyKey, String taskType,
                                  String runNo, int revisionNo, List<ArtifactRef> upstreams,
                                  int budget, String comment, Map<String, String> variables) {
        return new TaskEnvelope(taskId, idempotencyKey, taskType, runNo, revisionNo,
                upstreams == null ? List.of() : upstreams, budget,
                comment == null ? "" : comment,
                variables == null ? Map.of() : variables);
    }
}
