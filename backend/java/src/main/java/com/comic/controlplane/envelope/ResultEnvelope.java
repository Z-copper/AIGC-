package com.comic.controlplane.envelope;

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
        boolean needsHuman             // 修订用尽，需转人工
) {
    public static final String STATUS_OK = "ok";
    public static final String STATUS_INSUFFICIENT = "insufficient_evidence";
    public static final String STATUS_FAILED = "failed";
}
