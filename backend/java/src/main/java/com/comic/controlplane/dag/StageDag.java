package com.comic.controlplane.dag;

import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

/**
 * 一个阶段的 DAG。
 */
public record StageDag(String stage, List<DagNode> nodes) {

    public StageDag {
        nodes = List.copyOf(nodes);
    }

    public DagNode node(String stepKey) {
        return nodes.stream()
                .filter(n -> n.stepKey().equals(stepKey))
                .findFirst()
                .orElseThrow(() -> new IllegalArgumentException("未知环节: " + stepKey));
    }

    public Map<String, DagNode> index() {
        return nodes.stream().collect(Collectors.toMap(DagNode::stepKey, n -> n));
    }

    public int gateCount() {
        return (int) nodes.stream().filter(DagNode::gate).count();
    }
}
