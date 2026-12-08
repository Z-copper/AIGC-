package com.comic.controlplane.api;

import com.comic.controlplane.config.ControlPlaneProperties;
import com.comic.controlplane.dag.DagNode;
import com.comic.controlplane.dag.DagRegistry;
import com.comic.controlplane.dag.StageDag;
import com.comic.controlplane.envelope.ArtifactRef;
import com.comic.controlplane.envelope.ResultEnvelope;
import com.comic.controlplane.envelope.TaskEnvelope;
import com.comic.controlplane.repo.RunRepository;
import com.comic.controlplane.state.EventType;
import com.comic.controlplane.state.Stage;
import com.comic.controlplane.state.StateMachine;
import com.comic.controlplane.state.StepState;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * 工作流控制面的业务入口。
 * 规矩：步骤状态只能由事件推进；每次状态变化与事件写入在同一个事务里。
 */
@Service
public class RunService {

    private final RunRepository repo;
    private final DagRegistry registry;
    private final AgentDispatcher dispatcher;
    private final ControlPlaneProperties props;
    private final CastService castService;

    public RunService(RunRepository repo, DagRegistry registry, AgentDispatcher dispatcher,
                      ControlPlaneProperties props, CastService castService) {
        this.repo = repo;
        this.registry = registry;
        this.dispatcher = dispatcher;
        this.props = props;
        this.castService = castService;
    }

    public int totalNodes() {
        return registry.totalNodes();
    }

    // ---------------------------------------------------------------- 创建

    @Transactional
    public ApiResponse.CreateRunData create(String stageName, long projectId, int budgetCredit) {
        Stage stage;
        try {
            stage = Stage.valueOf(stageName.toUpperCase());
        } catch (Exception e) {
            throw new ApiError(400, "stage 只能是 MARKET / STORY / BOARD / MEDIA");
        }
        if (budgetCredit <= 0) {
            throw new ApiError(400, "budgetCredit 必须大于 0");
        }

        String prefix = "R" + LocalDate.now().format(DateTimeFormatter.BASIC_ISO_DATE) + "-";
        String runNo = prefix + String.format("%04d", repo.countRunsByPrefix(prefix) + 1);

        long runId = repo.insertRun(runNo, projectId, stage.name(), budgetCredit);
        repo.insertBudgetToken(runId, budgetCredit);

        StageDag dag = registry.get(stage);
        for (DagNode node : dag.nodes()) {
            boolean ready = !node.hasDependency();
            repo.insertStep(runId, node.stepKey(), ready ? StepState.READY.name() : StepState.PENDING.name(), node.gate());
        }
        // 初始就绪的环节也留痕
        for (RunRepository.StepRow step : repo.listSteps(runId)) {
            if (StepState.READY.name().equals(step.state())) {
                repo.appendEvent(runId, step.id(), EventType.READY.name(),
                        "init-" + step.stepKey(), AgentDispatcher.fingerprint(runNo + "|init|" + step.stepKey()), null);
            }
        }

        return new ApiResponse.CreateRunData(runNo, stage.name(), "READY",
                briefs(repo.listSteps(runId), dag), dag.gateCount(), budgetCredit);
    }

    // ---------------------------------------------------------------- 派发

    @Transactional
    public ApiResponse.DispatchData dispatch(String runNo) {
        RunRepository.RunRow run = mustFindRun(runNo);
        Stage stage = Stage.valueOf(run.stage());
        StageDag dag = registry.get(stage);
        int maxRounds = props.revision().maxRounds();

        // 上次派发没等到回执（进程被杀 / 超时）的环节，会一直停在 RUNNING。
        // 在这里捡回来重新执行；幂等键不变，重跑仍按同一个 taskId 记账。
        int recovered = recoverStranded(run);
        if (recovered > 0) {
            System.out.println("[control-plane] 捡回 " + recovered + " 个停在 RUNNING 的环节: " + runNo);
        }

        // 失败过的环节，下一次派发时重试（每次 +1 轮）
        for (RunRepository.StepRow step : repo.listSteps(run.id())) {
            if (StepState.FAILED.name().equals(step.state()) && step.revisionNo() < maxRounds) {
                String key = step.idempotencyKey() == null ? "-" : step.idempotencyKey();
                String taskId = key.startsWith("t-") ? key : "t-" + key.substring(Math.max(0, key.length() - 16));
                repo.appendEvent(run.id(), step.id(), EventType.RETRY.name(), taskId,
                        AgentDispatcher.fingerprint(key + "|retry|" + step.revisionNo()), null);
                repo.updateStep(step.id(), StepState.READY.name(), step.revisionNo() + 1, key);
            }
        }

        promote(run, dag);
        int dispatched = 0;

        for (int guard = 0; guard < 200; guard++) {
            List<RunRepository.StepRow> ready = repo.listSteps(run.id()).stream()
                    .filter(s -> StepState.READY.name().equals(s.state()))
                    .toList();
            if (ready.isEmpty()) {
                break;
            }
            for (RunRepository.StepRow step : ready) {
                RunRepository.StepRow fresh = repo.findStep(run.id(), step.stepKey()).orElse(null);
                if (fresh == null || !StepState.READY.name().equals(fresh.state())) {
                    continue;
                }
                execute(run, dag, fresh, maxRounds);
                dispatched++;
            }
            promote(run, dag);
        }

        List<RunRepository.StepRow> steps = repo.listSteps(run.id());
        String status = computeStatus(steps);
        repo.updateRunStatus(run.id(), status, run.spentCredit());

        Map<String, String> states = new LinkedHashMap<>();
        steps.forEach(s -> states.put(s.stepKey(), s.state()));
        return new ApiResponse.DispatchData(runNo, status, dispatched, next(steps), states);
    }

    /**
     * 把停在 RUNNING 的环节捡回来。
     * 判断依据：这个环节是 RUNNING，但既没有成功的回执事件，也没有失败的。
     * 说明上一次派发中途断了。恢复时只把状态退回 READY 并记一条 RECOVER 事件，
     * 幂等键原样保留——重跑仍是同一个 taskId，下游可据此去重。
     */
    private int recoverStranded(RunRepository.RunRow run) {
        int recovered = 0;
        for (RunRepository.StepRow step : repo.listSteps(run.id())) {
            if (!StepState.RUNNING.name().equals(step.state())) {
                continue;
            }
            String key = step.idempotencyKey() == null
                    ? AgentDispatcher.fingerprint(run.runNo() + "|" + step.stepKey() + "|" + step.revisionNo())
                    : step.idempotencyKey();
            String taskId = "t-" + key.substring(0, 16);
            String fp = AgentDispatcher.fingerprint(key + "|recover|" + step.revisionNo());
            if (!repo.eventExists(taskId, EventType.RECOVER.name(), fp)) {
                repo.appendEvent(run.id(), step.id(), EventType.RECOVER.name(), taskId, fp,
                        "上次派发没有回执，重新执行");
            }
            repo.updateStep(step.id(), StepState.READY.name(), step.revisionNo(), key);
            recovered++;
        }
        return recovered;
    }

    private void execute(RunRepository.RunRow run, StageDag dag, RunRepository.StepRow step, int maxRounds) {
        DagNode node = dag.node(step.stepKey());

        List<ArtifactRef> upstream = new ArrayList<>();
        for (String dep : node.dependsOn()) {
            repo.findStep(run.id(), dep)
                    .flatMap(d -> repo.latestArtifactOf(d.id()))
                    .ifPresent(a -> upstream.add(ArtifactRef.of(a.refUri())));
        }

        String upstreamFp = AgentDispatcher.upstreamFingerprint(upstream);
        String key = AgentDispatcher.fingerprint(
                run.runNo() + "|" + step.stepKey() + "|" + step.revisionNo() + "|" + upstreamFp);
        String taskId = "t-" + key.substring(0, 16);
        String comment = step.revisionNo() > 0 ? repo.lastRemark(run.id(), step.id()).orElse("") : "";

        if (!repo.eventExists(taskId, EventType.DISPATCH.name(), key)) {
            repo.appendEvent(run.id(), step.id(), EventType.DISPATCH.name(), taskId, key, null);
        }
        repo.updateStep(step.id(), StepState.RUNNING.name(), step.revisionNo(), key);

        TaskEnvelope envelope = TaskEnvelope.of(taskId, key, step.stepKey(), run.runNo(),
                step.revisionNo(), upstream, 0, comment);
        ResultEnvelope result = dispatcher.dispatch(envelope);

        StateMachine.AfterResult after = StateMachine.afterResult(
                step.gate(), result.status(), step.revisionNo(), maxRounds);

        String fp = after.event() == EventType.SUCCEED && result.payloadFp() != null
                ? result.payloadFp() : key;

        if (!repo.eventExists(taskId, after.event().name(), fp)) {
            repo.appendEvent(run.id(), step.id(), after.event().name(), taskId, fp, null);
            boolean produced = after.state() == StepState.SUCCEEDED || after.state() == StepState.WAITING_GATE;
            if (produced && result.artifactRef() != null) {
                repo.insertArtifact(run.id(), step.id(), result.artifactRef().type(),
                        result.artifactRef().toUri(), result.payloadFp() == null ? fp : result.payloadFp());
            }
        }
        repo.updateStep(step.id(), after.state().name(), after.revisionNo(), key);
    }

    /** 前置都成功的 PENDING 环节置为 READY，并记事件。 */
    private void promote(RunRepository.RunRow run, StageDag dag) {
        Map<String, RunRepository.StepRow> byKey = new LinkedHashMap<>();
        repo.listSteps(run.id()).forEach(s -> byKey.put(s.stepKey(), s));

        for (DagNode node : dag.nodes()) {
            RunRepository.StepRow step = byKey.get(node.stepKey());
            if (step == null || !StepState.PENDING.name().equals(step.state())) {
                continue;
            }
            boolean allDone = node.dependsOn().stream()
                    .allMatch(dep -> byKey.containsKey(dep)
                            && StepState.SUCCEEDED.name().equals(byKey.get(dep).state()));
            if (allDone) {
                repo.markStepReady(step.id());
                repo.appendEvent(run.id(), step.id(), EventType.READY.name(),
                        "sys-" + step.stepKey() + "-" + step.revisionNo(),
                        AgentDispatcher.fingerprint(run.runNo() + "|ready|" + step.stepKey() + "|" + step.revisionNo()),
                        null);
                step = repo.findStep(run.id(), node.stepKey()).orElse(step);
                byKey.put(node.stepKey(), step);
            }
        }
    }

    // ---------------------------------------------------------------- 人工门

    @Transactional
    public ApiResponse.GateData decide(String runNo, String stepKey, String decision, String comment) {
        RunRepository.RunRow run = mustFindRun(runNo);
        RunRepository.StepRow step = repo.findStep(run.id(), stepKey)
                .orElseThrow(() -> new ApiError(404, "没有这个环节: " + stepKey));

        if (!step.gate()) {
            throw new ApiError(400, "该环节不是人工门: " + stepKey);
        }
        if (!StepState.WAITING_GATE.name().equals(step.state())) {
            throw new ApiError(409, "环节当前状态是 " + step.state() + "，只有等待确认时才能决策");
        }

        // 定妆图这道门多一道校验：人物得逐个审过，才能整门放行
        if (CastService.STEP_REFIMAGE.equals(stepKey) && "APPROVE".equalsIgnoreCase(decision)) {
            List<String> pending = castService.pendingApprovals(runNo);
            if (!pending.isEmpty()) {
                throw new ApiError(409, "还有角色没过审：" + String.join("、", pending)
                        + "，先在「人物审查」里逐个确认满意");
            }
        }

        String key = step.idempotencyKey() == null
                ? AgentDispatcher.fingerprint(runNo + "|" + stepKey + "|" + step.revisionNo())
                : step.idempotencyKey();
        String taskId = "t-" + key.substring(0, 16);

        StateMachine.AfterGate after = StateMachine.afterGateDecision(
                decision, step.revisionNo(), props.revision().maxRounds());
        String fp = AgentDispatcher.fingerprint(key + "|" + after.event().name());
        long seq = repo.appendEvent(run.id(), step.id(), after.event().name(), taskId, fp, comment);
        repo.updateStep(step.id(), after.state().name(), after.revisionNo(), key);

        StageDag dag = registry.get(Stage.valueOf(run.stage()));
        promote(run, dag);
        List<RunRepository.StepRow> steps = repo.listSteps(run.id());
        repo.updateRunStatus(run.id(), computeStatus(steps), run.spentCredit());

        return new ApiResponse.GateData(stepKey, after.state().name(), after.revisionNo(), seq);
    }

    // ---------------------------------------------------------------- 查询

    public ApiResponse.TimelineData timeline(String runNo, long fromSeq) {
        RunRepository.RunRow run = mustFindRun(runNo);
        List<ApiResponse.TimelineEvent> events = repo.listEvents(run.id(), fromSeq).stream()
                .map(e -> new ApiResponse.TimelineEvent(e.seq(), e.stepKey(), e.type(), e.taskId(),
                        e.fp() == null ? "" : shorten(e.fp()), e.remark()))
                .toList();
        return new ApiResponse.TimelineData(events, run.spentCredit(), next(repo.listSteps(run.id())));
    }

    public ApiResponse.RunDetail detail(String runNo) {
        RunRepository.RunRow run = mustFindRun(runNo);
        StageDag dag = registry.get(Stage.valueOf(run.stage()));
        List<RunRepository.StepRow> steps = repo.listSteps(run.id());
        List<ApiResponse.ArtifactView> artifacts = repo.listArtifacts(run.id()).stream()
                .map(a -> new ApiResponse.ArtifactView(a.stepKey(), a.artifactType(), a.refUri(), a.version()))
                .toList();
        return new ApiResponse.RunDetail(run.runNo(), run.stage(), run.status(), run.budgetCredit(),
                run.spentCredit(), dag.gateCount(), briefs(steps, dag), artifacts);
    }

    public List<ApiResponse.StepBrief> listRuns() {
        return List.of();
    }

    // ---------------------------------------------------------------- 工具

    private RunRepository.RunRow mustFindRun(String runNo) {
        return repo.findRun(runNo).orElseThrow(() -> new ApiError(404, "没有这个运行: " + runNo));
    }

    private List<ApiResponse.StepBrief> briefs(List<RunRepository.StepRow> steps, StageDag dag) {
        Map<String, DagNode> index = dag.index();
        return steps.stream()
                .map(s -> new ApiResponse.StepBrief(s.stepKey(),
                        Optional.ofNullable(index.get(s.stepKey())).map(DagNode::label).orElse(s.stepKey()),
                        s.state(), s.gate(), s.revisionNo()))
                .toList();
    }

    private String computeStatus(List<RunRepository.StepRow> steps) {
        boolean allSucceeded = !steps.isEmpty() && steps.stream()
                .allMatch(s -> StepState.SUCCEEDED.name().equals(s.state()));
        if (allSucceeded) {
            return StepState.SUCCEEDED.name();
        }
        for (StepState candidate : List.of(StepState.ESCALATED, StepState.WAITING_GATE,
                StepState.RUNNING, StepState.READY, StepState.FAILED)) {
            boolean hit = steps.stream().anyMatch(s -> candidate.name().equals(s.state()));
            if (hit) {
                return candidate.name();
            }
        }
        return StepState.PENDING.name();
    }

    private String next(List<RunRepository.StepRow> steps) {
        for (RunRepository.StepRow s : steps) {
            if (StepState.WAITING_GATE.name().equals(s.state())) {
                return "HUMAN:" + s.stepKey();
            }
        }
        for (RunRepository.StepRow s : steps) {
            if (StepState.READY.name().equals(s.state())) {
                return "AGENT:" + s.stepKey();
            }
        }
        for (RunRepository.StepRow s : steps) {
            if (StepState.FAILED.name().equals(s.state()) || StepState.ESCALATED.name().equals(s.state())) {
                return "HUMAN:" + s.stepKey();
            }
        }
        return null;
    }

    private String shorten(String fp) {
        return fp.length() > 8 ? fp.substring(0, 8) : fp;
    }
}
