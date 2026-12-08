package com.comic.controlplane.api;

import com.comic.controlplane.dag.DagNode;
import com.comic.controlplane.dag.DagRegistry;
import com.comic.controlplane.dag.StageDag;
import com.comic.controlplane.repo.AdminRepository;
import com.comic.controlplane.state.Stage;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 管理端治理视图：流程模板、行业知识、质量规矩、对账、运行审计。
 *
 * 五个接口全部只读，且都带 `targetCount`（文档口径的目标数量）与 `count`（当前实际）。
 * 一起返回是为了让页面能直接说「17 / 138 条」——如果只回实际数量，
 * 页面就得自己硬编码目标值，那又是假数据。
 */
@RestController
@RequestMapping("/api/admin")
public class AdminController {

    private final DagRegistry dagRegistry;
    private final AdminRepository repo;
    private final SkillBlockService skillBlocks;

    public AdminController(DagRegistry dagRegistry, AdminRepository repo, SkillBlockService skillBlocks) {
        this.dagRegistry = dagRegistry;
        this.repo = repo;
        this.skillBlocks = skillBlocks;
    }

    private static String stageLabel(Stage s) {
        return switch (s) {
            case MARKET -> "市场分析";
            case STORY -> "故事开发";
            case BOARD -> "分镜与资产";
            case MEDIA -> "媒体生成";
        };
    }

    public record NodeView(String stepKey, String label, List<String> dependsOn, boolean gate, int credit) {
    }

    public record StageView(String stage, String label, List<NodeView> nodes, int gates, int credits) {
    }

    public record WorkflowData(List<StageView> stages, int totalNodes, int totalGates, int totalCredits) {
    }

    /** 流程模板：直接读 DagRegistry（内存里的 workflow.dag），不是另一份副本。 */
    @GetMapping("/workflow")
    public ApiResponse workflow() {
        List<StageView> stages = new ArrayList<>();
        int nodes = 0, gates = 0, credits = 0;
        for (StageDag dag : dagRegistry.all()) {
            List<NodeView> list = new ArrayList<>();
            int stageGates = 0, stageCredits = 0;
            for (DagNode n : dag.nodes()) {
                list.add(new NodeView(n.stepKey(), n.label(), n.dependsOn(), n.gate(), n.credit()));
                if (n.gate()) {
                    stageGates++;
                }
                stageCredits += n.credit();
            }
            nodes += list.size();
            gates += stageGates;
            credits += stageCredits;
            stages.add(new StageView(dag.stage(), stageLabel(Stage.valueOf(dag.stage())),
                    list, stageGates, stageCredits));
        }
        return ApiResponse.ok(new WorkflowData(stages, nodes, gates, credits));
    }

    public record SkillBlockData(List<SkillBlockService.SkillBlockView> blocks, int count,
                                 int targetCount, Map<String, Integer> byDomain) {
    }

    /** 行业知识：扫 skills/L1，目标是文档里的 28 块。 */
    @GetMapping("/skill-blocks")
    public ApiResponse skillBlocks() {
        List<SkillBlockService.SkillBlockView> blocks = skillBlocks.blocks();
        Map<String, Integer> byDomain = new LinkedHashMap<>();
        for (SkillBlockService.SkillBlockView b : blocks) {
            byDomain.merge(b.domain(), 1, Integer::sum);
        }
        return ApiResponse.ok(new SkillBlockData(blocks, blocks.size(), 28, byDomain));
    }

    public record JudgeRuleData(List<AdminRepository.JudgeRule> rules, int count,
                                int targetCount, Map<String, Integer> byScope) {
    }

    /** 质量规矩：读 judge_rule 表，目标是文档里的 138 条。 */
    @GetMapping("/judge-rules")
    public ApiResponse judgeRules() {
        List<AdminRepository.JudgeRule> rules = repo.judgeRules();
        Map<String, Integer> byScope = new LinkedHashMap<>();
        for (AdminRepository.JudgeRule r : rules) {
            byScope.merge(r.scope(), 1, Integer::sum);
        }
        return ApiResponse.ok(new JudgeRuleData(rules, rules.size(), 138, byScope));
    }

    public record ReconcileData(List<AdminRepository.ReconcileRow> records, int count,
                                int totalEst, int totalActual, int totalDiff) {
    }

    @GetMapping("/reconcile")
    public ApiResponse reconcile(@RequestParam(defaultValue = "100") int limit) {
        List<AdminRepository.ReconcileRow> rows = repo.reconciles(Math.min(limit, 500));
        int est = rows.stream().mapToInt(AdminRepository.ReconcileRow::estTotal).sum();
        int actual = rows.stream().mapToInt(AdminRepository.ReconcileRow::actualTotal).sum();
        return ApiResponse.ok(new ReconcileData(rows, rows.size(), est, actual, actual - est));
    }

    public record AuditData(List<AdminRepository.AuditRun> runs, int count) {
    }

    @GetMapping("/audit")
    public ApiResponse audit(@RequestParam(defaultValue = "50") int limit) {
        List<AdminRepository.AuditRun> rows = repo.auditRuns(Math.min(limit, 200));
        return ApiResponse.ok(new AuditData(rows, rows.size()));
    }

    public record AuditDetail(String runNo, List<AdminRepository.StepFault> faults) {
    }

    /** 单次运行出过问题的环节。断点续跑用现成的 POST /api/runs/{runNo}/dispatch。 */
    @GetMapping("/audit/{runNo}")
    public ApiResponse auditDetail(@PathVariable String runNo) {
        return ApiResponse.ok(new AuditDetail(runNo, repo.faultsOf(runNo)));
    }
}
