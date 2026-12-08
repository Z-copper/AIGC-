package com.comic.controlplane.dag;

import com.comic.controlplane.state.Stage;
import org.springframework.core.io.ClassPathResource;
import org.springframework.stereotype.Component;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.EnumMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * 从 classpath 的 workflow.dag 读取四个阶段的 DAG。
 * 启动时做两项校验：依赖必须存在；不允许成环。
 */
@Component
public class DagRegistry {

    private final Map<Stage, StageDag> dags = new EnumMap<>(Stage.class);

    public DagRegistry() {
        load();
    }

    public StageDag get(Stage stage) {
        StageDag dag = dags.get(stage);
        if (dag == null) {
            throw new IllegalArgumentException("未定义阶段: " + stage);
        }
        return dag;
    }

    public int totalNodes() {
        return dags.values().stream().mapToInt(d -> d.nodes().size()).sum();
    }

    public int totalGates() {
        return dags.values().stream().mapToInt(StageDag::gateCount).sum();
    }

    /** 全部阶段，按 Stage 声明顺序（MARKET → STORY → BOARD → MEDIA）。给流程模板页用。 */
    public List<StageDag> all() {
        List<StageDag> out = new ArrayList<>();
        for (Stage s : Stage.values()) {
            StageDag d = dags.get(s);
            if (d != null) {
                out.add(d);
            }
        }
        return out;
    }

    private void load() {
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                new ClassPathResource("workflow.dag").getInputStream(), StandardCharsets.UTF_8))) {

            Stage current = null;
            List<DagNode> buffer = new ArrayList<>();

            String line;
            while ((line = reader.readLine()) != null) {
                String text = line.trim();
                if (text.isEmpty() || text.startsWith("#")) {
                    continue;
                }
                if (text.startsWith("[") && text.endsWith("]")) {
                    if (current != null) {
                        dags.put(current, checked(current, buffer));
                    }
                    current = Stage.valueOf(text.substring(1, text.length() - 1));
                    buffer = new ArrayList<>();
                    continue;
                }
                if (current == null) {
                    throw new IllegalStateException("workflow.dag 里步骤出现在阶段之前: " + text);
                }
                buffer.add(parseNode(text));
            }
            if (current != null) {
                dags.put(current, checked(current, buffer));
            }
        } catch (IOException e) {
            throw new IllegalStateException("读取 workflow.dag 失败", e);
        }
    }

    private DagNode parseNode(String text) {
        String[] parts = text.split("\\|");
        if (parts.length < 3) {
            throw new IllegalStateException("步骤定义至少要有 键|名称|依赖 三段: " + text);
        }
        String key = parts[0].trim();
        String label = parts[1].trim();
        String deps = parts[2].trim();
        boolean gate = parts.length >= 4 && "GATE".equalsIgnoreCase(parts[3].trim());
        int credit = 0;
        if (parts.length >= 5) {
            try {
                credit = Integer.parseInt(parts[4].trim());
            } catch (NumberFormatException e) {
                throw new IllegalStateException("第 5 列必须是整数积分: " + text);
            }
        }
        List<String> dependsOn = deps.equals("-") || deps.isEmpty()
                ? List.of()
                : List.of(deps.split(",")).stream().map(String::trim).toList();
        return new DagNode(key, label, dependsOn, gate, credit);
    }

    /** 校验依赖存在且无环。 */
    private StageDag checked(Stage stage, List<DagNode> nodes) {
        Map<String, DagNode> index = nodes.stream().collect(java.util.stream.Collectors.toMap(DagNode::stepKey, n -> n));
        for (DagNode n : nodes) {
            for (String dep : n.dependsOn()) {
                if (!index.containsKey(dep)) {
                    throw new IllegalStateException(
                            "阶段 " + stage + " 的环节 " + n.stepKey() + " 依赖了不存在的环节 " + dep);
                }
            }
        }
        // 简单拓扑检测
        Set<String> visiting = new HashSet<>();
        Set<String> done = new HashSet<>();
        for (DagNode n : nodes) {
            visit(n, index, visiting, done);
        }
        return new StageDag(stage.name(), nodes);
    }

    private void visit(DagNode node, Map<String, DagNode> index, Set<String> visiting, Set<String> done) {
        if (done.contains(node.stepKey())) {
            return;
        }
        if (!visiting.add(node.stepKey())) {
            throw new IllegalStateException("工作流出现环，涉及环节: " + node.stepKey());
        }
        for (String dep : node.dependsOn()) {
            visit(index.get(dep), index, visiting, done);
        }
        visiting.remove(node.stepKey());
        done.add(node.stepKey());
    }
}
