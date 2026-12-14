package com.comic.controlplane.api.common;

import java.util.List;
import java.util.Map;

/** 统一返回格式：{"code":0,"msg":"ok","data":{...}}，与原资料一致。 */
public record ApiResponse(int code, String msg, Object data) {

    public static ApiResponse ok(Object data) {
        return new ApiResponse(0, "ok", data);
    }

    public static ApiResponse fail(String msg) {
        return new ApiResponse(1, msg, null);
    }

    // ---------- data 的形状 ----------

    public record StepBrief(String stepKey, String label, String state, boolean isGate, int revisionNo) {
    }

    public record CreateRunData(String runNo, String stage, String status, List<StepBrief> steps,
                                int gates, int budgetCredit) {
    }

    public record DispatchData(String runNo, String status, int dispatched, String next,
                               Map<String, String> stepStates) {
    }

    public record GateData(String stepKey, String state, int revisionNo, long eventSeq) {
    }

    public record TimelineData(List<TimelineEvent> events, int spentCredit, String next) {
    }

    public record TimelineEvent(long seq, String step, String type, String taskId, String fp, String remark) {
    }

    public record RunDetail(String runNo, long projectId, String stage, String status, int budgetCredit, int spentCredit,
                            int gates, List<StepBrief> steps, List<ArtifactView> artifacts) {
    }

    public record ArtifactView(String stepKey, String type, String refUri, int version) {
    }

    /**
     * 项目卡片：项目本身 + 它最新那次运行的进度与花费。
     * displayStatus 是给人看的三态（草稿 / 制作中 / 已完成），由运行状态推导，不额外存库。
     */
    public record ProjectView(long id, String name, String topic, String genre, String artStyle,
                              int episodeCount, int budgetPerEpisode, String coverRef,
                              String displayStatus, String runNo, String stage, String runStatus,
                              int stepsDone, int stepsTotal, int spentCredit, int budgetCredit,
                              String updated) {
    }
}
