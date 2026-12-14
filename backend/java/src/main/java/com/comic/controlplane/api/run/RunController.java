package com.comic.controlplane.api.run;

import com.comic.controlplane.api.common.ApiResponse;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

/** 控制面对外接口（第一期 5 个）。统一返回 {code,msg,data}。 */
@RestController
@RequestMapping("/api")
public class RunController {

    private final RunService service;
    private final RunScheduler scheduler;

    public RunController(RunService service, RunScheduler scheduler) {
        this.service = service;
        this.scheduler = scheduler;
    }

    public record CreateRunRequest(String stage, Long projectId, Integer budgetCredit) {
    }

    public record GateDecisionRequest(String decision, String comment) {
    }

    /** 建运行后自动开跑，不用再点一次派发。 */
    @PostMapping("/runs")
    public ApiResponse createRun(@RequestBody CreateRunRequest body) {
        String stage = body.stage() == null ? "" : body.stage();
        long projectId = body.projectId() == null ? 1L : body.projectId();
        int budget = body.budgetCredit() == null ? 600 : body.budgetCredit();
        ApiResponse.CreateRunData data = service.create(stage, projectId, budget);
        scheduler.trigger(data.runNo());
        return ApiResponse.ok(data);
    }

    /**
     * 触发推进。异步执行，立即返回——真模型下跑一条链要几十秒，同步等必然超时。
     * 想知道跑到哪，轮询 GET /api/runs/{runNo}。
     */
    @PostMapping("/runs/{runNo}/dispatch")
    public ApiResponse dispatch(@PathVariable String runNo) {
        boolean queued = scheduler.trigger(runNo);
        return ApiResponse.ok(Map.of(
                "runNo", runNo,
                "queued", queued,
                "hint", queued ? "已提交后台推进，轮询 /api/runs/" + runNo + " 看进度"
                        : "该运行正在推进中，已安排结束后再次检查"));
    }

    /** 门决策后自动续跑：放行和打回都要往下走，打回是重跑当前环节。 */
    @PostMapping("/runs/{runNo}/gates/{stepKey}/decision")
    public ApiResponse decide(@PathVariable String runNo, @PathVariable String stepKey,
                              @RequestBody GateDecisionRequest body) {
        ApiResponse.GateData data = service.decide(runNo, stepKey, body.decision(), body.comment());
        scheduler.trigger(runNo);
        return ApiResponse.ok(data);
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
        var data = service.raiseBudget(runNo, limit);
        scheduler.trigger(runNo);
        return ApiResponse.ok(data);
    }

    @GetMapping("/meta")
    public ApiResponse meta() {
        return ApiResponse.ok(Map.of("nodes", service.totalNodes()));
    }

    @GetMapping("/runs")
    public ApiResponse runs() {
        return ApiResponse.ok(service.listRuns());
    }
}
