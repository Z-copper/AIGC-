package com.comic.controlplane.envelope;

import java.util.Map;

/**
 * 结果信封：Python agent-runtime 回给 Java 控制面的结果契约。
 * 只回状态和产物引用，不夹带「下一步该干嘛」——下一步由 Java 状态机决定。
 */
public record ResultEnvelope(
        String taskId,
        String status,                 // ok / insufficient_evidence / failed
        ArtifactRef artifactRef,       // 产物引用
        String payloadFp,              // 结果规范 JSON 指纹 sha256
        String judgeSummary,           // 判据汇总（failed 数等）
        boolean needsHuman,            // 修订用尽，需转人工
        Usage usage                    // 模型用量，可为空（mock 或未调用）
) {
    public static final String STATUS_OK = "ok";
    public static final String STATUS_INSUFFICIENT = "insufficient_evidence";
    public static final String STATUS_FAILED = "failed";

    /** 文本模型用量明细。控制面按它记 token、落事件，账单才对得上。 */
    public record Usage(int calls, int tokensIn, int tokensOut,
                        Map<String, Map<String, Integer>> perModel) {

        public int totalTokens() {
            return tokensIn + tokensOut;
        }

        /** 主要模型名（取调用次数最多的那个）。 */
        public String mainModel() {
            if (perModel == null || perModel.isEmpty()) {
                return "";
            }
            return perModel.entrySet().stream()
                    .max(Map.Entry.comparingByValue((a, b) -> Integer.compare(
                            a.getOrDefault("calls", 0), b.getOrDefault("calls", 0))))
                    .map(Map.Entry::getKey)
                    .orElse("");
        }
    }
}
