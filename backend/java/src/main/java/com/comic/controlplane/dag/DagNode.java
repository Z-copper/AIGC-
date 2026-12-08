package com.comic.controlplane.dag;

import java.util.List;

/**
 * 一个 DAG 节点（工作流环节）。
 * @param stepKey   步骤键，例如 story.outline
 * @param label     中文名
 * @param dependsOn 前置依赖的步骤键
 * @param gate      是否为人工确认点（人工门是挂在环节上的标记）
 */
public record DagNode(String stepKey, String label, List<String> dependsOn, boolean gate) {

    public DagNode {
        dependsOn = dependsOn == null ? List.of() : List.copyOf(dependsOn);
    }

    public boolean hasDependency() {
        return !dependsOn.isEmpty();
    }
}
