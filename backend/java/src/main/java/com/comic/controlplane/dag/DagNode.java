package com.comic.controlplane.dag;

import java.util.List;

/**
 * 一个 DAG 节点（工作流环节）。
 *
 * @param stepKey   步骤键，例如 story.outline
 * @param label     中文名
 * @param dependsOn 前置依赖的步骤键
 * @param gate      是否为人工确认点（人工门是挂在环节上的标记）
 * @param credit    这一步的预占积分（派发前冻结，成功后按实扣结算，失败释放）
 */
public record DagNode(String stepKey, String label, List<String> dependsOn, boolean gate, int credit) {

    public DagNode {
        dependsOn = dependsOn == null ? List.of() : List.copyOf(dependsOn);
        credit = Math.max(0, credit);
    }

    public boolean hasDependency() {
        return !dependsOn.isEmpty();
    }

    /** 是否属于媒体阶段（真正要花钱出图出片的环节）。 */
    public boolean isMedia() {
        return stepKey.startsWith("media.");
    }
}
