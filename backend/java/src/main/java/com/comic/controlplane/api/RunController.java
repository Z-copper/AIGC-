package com.comic.controlplane.api;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.Map;

/** 控制面对外接口（第一期 5 个）。统一返回 {code,msg,data}。 */
@RestController
@RequestMapping("/api")
public class RunController {

    private final RunService service;

    public RunController(RunService service) {
        this.service = service;
    }

    public record CreateRunRequest(String stage, Long projectId, Integer budgetCredit) {
    }

    public record GateDecisionRequest(String decision, String comment) {
    }

    @PostMapping("/runs")
    public ApiResponse createRun(@RequestBody CreateRunRequest body) {
        String stage = body.stage() == null ? "" : body.stage();
        long projectId = body.projectId() == null ? 1L : body.projectId();
        int budget = body.budgetCredit() == null ? 600 : body.budgetCredit();
        return ApiResponse.ok(service.create(stage, projectId, budget));
    }

    @PostMapping("/runs/{runNo}/dispatch")
    public ApiResponse dispatch(@PathVariable String runNo) {
        return ApiResponse.ok(service.dispatch(runNo));
    }

    @PostMapping("/runs/{runNo}/gates/{stepKey}/decision")
    public ApiResponse decide(@PathVariable String runNo, @PathVariable String stepKey,
                              @RequestBody GateDecisionRequest body) {
        return ApiResponse.ok(service.decide(runNo, stepKey, body.decision(), body.comment()));
    }

    @GetMapping("/runs/{runNo}/timeline")
    public ApiResponse timeline(@PathVariable String runNo,
                                @RequestParam(defaultValue = "0") long fromSeq) {
        return ApiResponse.ok(service.timeline(runNo, fromSeq));
    }

    @GetMapping("/runs/{runNo}")
    public ApiResponse detail(@PathVariable String runNo) {
        return ApiResponse.ok(service.detail(runNo));
    }

    @GetMapping("/runs/{runNo}/budget")
    public ApiResponse budget(@PathVariable String runNo) {
        return ApiResponse.ok(service.budget(runNo));
    }

    public record RaiseBudgetRequest(Integer limitCredit) {
    }

    /** 调高上限并解除刹车：钱不够就停下等人工加额度，加完接着跑。 */
    @PostMapping("/runs/{runNo}/budget")
    public ApiResponse raiseBudget(@PathVariable String runNo, @RequestBody RaiseBudgetRequest body) {
        int limit = body.limitCredit() == null ? 0 : body.limitCredit();
        return ApiResponse.ok(service.raiseBudget(runNo, limit));
    }

    @GetMapping("/meta")
    public ApiResponse meta() {
        return ApiResponse.ok(Map.of("nodes", service.totalNodes()));
    }

    @GetMapping("/runs")
    public ApiResponse runs() {
        return ApiResponse.ok(List.of());
    }
}
