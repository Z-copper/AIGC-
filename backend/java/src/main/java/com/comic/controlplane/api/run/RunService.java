package com.comic.controlplane.api.run;

import com.comic.controlplane.api.cast.CastService;
import com.comic.controlplane.api.common.ApiError;
import com.comic.controlplane.api.common.ApiResponse;
import com.comic.controlplane.api.dispatch.AgentDispatcher;
import com.comic.controlplane.budget.BudgetService;
import com.comic.controlplane.budget.MediaGatewayClient;
import com.comic.controlplane.config.ControlPlaneProperties;
import com.comic.controlplane.dag.DagNode;
import com.comic.controlplane.dag.DagRegistry;
import com.comic.controlplane.dag.StageDag;
import com.comic.controlplane.envelope.ArtifactRef;
import com.comic.controlplane.envelope.ResultEnvelope;
import com.comic.controlplane.envelope.TaskEnvelope;
import com.comic.controlplane.repo.ProjectRepository;
import com.comic.controlplane.repo.RunRepository;
import com.comic.controlplane.state.EventType;
import com.comic.controlplane.state.Stage;
import com.comic.controlplane.state.StateMachine;
import com.comic.controlplane.state.StepState;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;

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

    private static final Logger log = LoggerFactory.getLogger(RunService.class);

    private final RunRepository repo;
    private final DagRegistry registry;
    private final AgentDispatcher dispatcher;
    private final ControlPlaneProperties props;
    private final CastService castService;
    private final BudgetService budgetService;
    private final MediaGatewayClient gateway;
    private final TransactionTemplate tx;
    private final ProjectRepository projects;

    /** 单集镜数与单镜秒数：先用固定值，第二期改成从分镜稿读真实值。 */
    private static final int SHOTS_PER_EPISODE = 14;
    private static final int SAMPLE_SHOTS = 2;
    private static final double SHOT_SECONDS = 4.0;

    public RunService(RunRepository repo, DagRegistry registry, AgentDispatcher dispatcher,
                      ControlPlaneProperties props, CastService castService,
                      BudgetService budgetService, MediaGatewayClient gateway,
                      TransactionTemplate tx, ProjectRepository projects) {
        this.repo = repo;
        this.registry = registry;
        this.dispatcher = dispatcher;
        this.props = props;
        this.castService = castService;
        this.budgetService = budgetService;
        this.gateway = gateway;
        this.tx = tx;
        this.projects = projects;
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

    /**
     * 派发：连续执行所有 READY 环节，跑到没人可跑为止（遇人工门 / 预算刹车 / 失败 / 全部完成）。
     *
     * 这里故意不开整体事务，改成「一个环节一个事务」。原因：每个环节都要拉一次 Python 子进程，
     * 把整条链包在一个事务里会长时间占住唯一的 SQLite 连接，前端查询全被堵住。
     * 代价是「跑一半崩了」会留下半条链——靠 recoverStranded 兜底。
     */
    public ApiResponse.DispatchData dispatch(String runNo) {
        RunRepository.RunRow run = mustFindRun(runNo);
        Stage stage = Stage.valueOf(run.stage());
        StageDag dag = registry.get(stage);
        int maxRounds = props.revision().maxRounds();

        // 上次派发没等到回执（进程被杀 / 超时）的环节，会一直停在 RUNNING。
        // 在这里捡回来重新执行；幂等键不变，重跑仍按同一个 taskId 记账。
        int recovered = tx.execute(s -> recoverStranded(run));
        if (recovered > 0) {
            log.info("[control-plane] 捡回 {} 个停在 RUNNING 的环节: {}", recovered, runNo);
        }

        // 失败过的环节，下一次派发时重试（每次 +1 轮）
        tx.executeWithoutResult(s -> retryFailed(run, maxRounds));
        tx.executeWithoutResult(s -> promote(run, dag));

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
                Prepared prepared;
                try {
                    MediaPlan plan = planMedia(run, fresh.stepKey());
                    prepared = tx.execute(s -> prepare(run, dag, fresh, plan));
                } catch (ApiError e) {
                    // 预算不够：环节事务已回滚，刹车状态跟着没了，得单独补一刀再往上抛
                    if (e.getMessage() != null && e.getMessage().contains("预算")) {
                        budgetService.brakeNow(run.id());
                    }
                    throw e;
                }
                // 模型调用必须在事务外：单连接 SQLite，事务里等模型十秒等于把整个控制面锁死；
                // 实测调度线程在事务中 spawn 子进程还会被系统直接以退出码 5 拒掉。
                final int actual;
                final ResultEnvelope result;
                try {
                    actual = invokeOutside(run, prepared);
                    result = dispatcher.dispatch(prepared.envelope());
                } catch (RuntimeException e) {
                    tx.executeWithoutResult(s -> {
                        budgetService.release(run.id(), prepared.reserved());
                        repo.appendEvent(run.id(), prepared.stepId(), EventType.BUDGET_RELEASE.name(),
                                prepared.taskId(),
                                flowFp(prepared.taskId(), EventType.BUDGET_RELEASE.name(),
                                        prepared.taskId() + "|release|" + prepared.reserved()),
                                "下单/派发失败，释放预占 " + prepared.reserved());
                    });
                    throw e;
                }
                tx.executeWithoutResult(s -> settle(run, prepared, result, actual, maxRounds));
                dispatched++;
            }
            tx.executeWithoutResult(s -> promote(run, dag));
        }

        List<RunRepository.StepRow> steps = repo.listSteps(run.id());
        String status = computeStatus(steps);
        repo.updateRunStatus(run.id(), status);

        Map<String, String> states = new LinkedHashMap<>();
        steps.forEach(s -> states.put(s.stepKey(), s.state()));
        return new ApiResponse.DispatchData(runNo, status, dispatched, next(steps), states);
    }

    /** 失败过的环节退回 READY，轮次 +1。 */
    private void retryFailed(RunRepository.RunRow run, int maxRounds) {
        for (RunRepository.StepRow step : repo.listSteps(run.id())) {
            if (StepState.FAILED.name().equals(step.state()) && step.revisionNo() < maxRounds) {
                String key = step.idempotencyKey() == null ? "-" : step.idempotencyKey();
                String taskId = key.startsWith("t-") ? key : "t-" + key.substring(Math.max(0, key.length() - 16));
                repo.appendEvent(run.id(), step.id(), EventType.RETRY.name(), taskId,
                        AgentDispatcher.fingerprint(key + "|retry|" + step.revisionNo()), null);
                repo.updateStep(step.id(), StepState.READY.name(), step.revisionNo() + 1, key);
            }
        }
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

            // 上次的预占没结算就挂在那里，直接重跑会二次预占。先把旧的释放掉。
            int outstanding = outstandingReserve(run.id(), step.stepKey());
            if (outstanding > 0) {
                budgetService.release(run.id(), outstanding);
                repo.appendEvent(run.id(), step.id(), EventType.BUDGET_RELEASE.name(), taskId,
                        flowFp(taskId, EventType.BUDGET_RELEASE.name(), taskId + "|recover-release|" + outstanding),
                        "上次预占未结算，恢复时释放 " + outstanding + " 积分");
            }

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

    /**
     * 该环节还挂着多少未结算的预占。
     * 口径：按顺序扫这个环节的事件，BUDGET_RESERVE 累加，遇到 COMMIT / RELEASE 就清零。
     */
    private int outstandingReserve(long runId, String stepKey) {
        int pending = 0;
        for (RunRepository.EventRow e : repo.listEvents(runId, 0)) {
            if (!stepKey.equals(e.stepKey())) {
                continue;
            }
            if (EventType.BUDGET_RESERVE.name().equals(e.type())) {
                pending += firstNumber(e.remark());
            } else if (EventType.BUDGET_COMMIT.name().equals(e.type())
                    || EventType.BUDGET_RELEASE.name().equals(e.type())) {
                pending = 0;
            }
        }
        return Math.max(0, pending);
    }

    /** 从「预占 64 积分（样片 2 镜）」这种备注里取第一个数字。 */
    private static int firstNumber(String text) {
        if (text == null || text.isBlank()) {
            return 0;
        }
        int i = 0;
        while (i < text.length() && !Character.isDigit(text.charAt(i))) {
            i++;
        }
        int j = i;
        while (j < text.length() && Character.isDigit(text.charAt(j))) {
            j++;
        }
        return i == j ? 0 : Integer.parseInt(text.substring(i, j));
    }

    /**
     * 一次派发拆成三段，中间那段绝对不能待在事务里。
     *
     * 实测：在事务里直接调模型（十秒级外部调用）时，调度线程连 Python 子进程都拉不起来，
     * 一律在 30 毫秒内以退出码 5 结束、没有任何输出；同一条派发代码放到 HTTP 线程里跑就正常。
     * 更根本的问题是 SQLite 连接池只有一个，事务里等模型十秒，等于把整个控制面锁死十秒。
     * 所以：事务内只做「预占 + 改状态 + 攒信封」，提交后再调模型，结果另起事务落库。
     */
    private record Prepared(long stepId, String taskId, String key, int revisionNo,
                            boolean gate, int reserved, MediaPlan plan, TaskEnvelope envelope) {
    }

    private Prepared prepare(RunRepository.RunRow run, StageDag dag, RunRepository.StepRow step, MediaPlan plan) {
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

        // ---- 预算：先问价再预占，跑完结算 ----
        int reserved = budgetService.reserve(run.id(), plan.reserve());
        if (reserved > 0) {
            repo.appendEvent(run.id(), step.id(), EventType.BUDGET_RESERVE.name(), taskId,
                    flowFp(taskId, EventType.BUDGET_RESERVE.name(), taskId + "|reserve|" + reserved),
                    "预占 " + reserved + " 积分" + (plan.note().isBlank() ? "" : "（" + plan.note() + "）"));
        }

        if (!repo.eventExists(taskId, EventType.DISPATCH.name(), key)) {
            repo.appendEvent(run.id(), step.id(), EventType.DISPATCH.name(), taskId, key, null);
        }
        repo.updateStep(step.id(), StepState.RUNNING.name(), step.revisionNo(), key);

        TaskEnvelope envelope = TaskEnvelope.of(taskId, key, step.stepKey(), run.runNo(),
                step.revisionNo(), upstream, reserved, comment, variablesOf(run));
        return new Prepared(step.id(), taskId, key, step.revisionNo(), step.gate(), reserved, plan, envelope);
    }

    /** 事务外调用：媒体环节先问网关要实扣额，再派模型。返回实扣额。 */
    private int invokeOutside(RunRepository.RunRow run, Prepared p) {
        GatewayCall call = p.plan().gatewayCall();
        if (call == null) {
            // 非媒体环节没有网关账单，按 DAG 定额实扣；媒体环节用网关返回的实扣额覆盖。
            return p.reserved();
        }
        return gateway.generate(run.runNo(), call.channel(), call.count(), call.totalSeconds());
    }

    /** 结果落库：判据结论、产物引用、结算、token 记账。 */
    private void settle(RunRepository.RunRow run, Prepared p, ResultEnvelope result, int actual, int maxRounds) {
        StateMachine.AfterResult after = StateMachine.afterResult(
                p.gate(), result.status(), p.revisionNo(), maxRounds);

        String fp = after.event() == EventType.SUCCEED && result.payloadFp() != null
                ? result.payloadFp() : p.key();

        if (!repo.eventExists(p.taskId(), after.event().name(), fp)) {
            // 成功记判据汇总（「判据 1/1 通过」），失败记失败来由（超时/退出码/stderr 摘要）。
            // 以前这里一律写 null，失败原因全丢在子进程里，事后只能靠猜。
            repo.appendEvent(run.id(), p.stepId(), after.event().name(), p.taskId(), fp, result.judgeSummary());
            boolean produced = after.state() == StepState.SUCCEEDED || after.state() == StepState.WAITING_GATE;
            if (produced && result.artifactRef() != null) {
                repo.insertArtifact(run.id(), p.stepId(), result.artifactRef().type(),
                        result.artifactRef().toUri(), result.payloadFp() == null ? fp : result.payloadFp());
            }
        }
        repo.updateStep(p.stepId(), after.state().name(), after.revisionNo(), p.key());

        // ---- 结算：成功按实扣，失败/没产出就释放 ----
        boolean settledOk = after.state() == StepState.SUCCEEDED
                || after.state() == StepState.WAITING_GATE;
        if (settledOk) {
            budgetService.settle(run.id(), p.reserved(), actual);
            repo.appendEvent(run.id(), p.stepId(), EventType.BUDGET_COMMIT.name(), p.taskId(),
                    flowFp(p.taskId(), EventType.BUDGET_COMMIT.name(),
                            p.taskId() + "|commit|" + p.reserved() + "|" + actual),
                    "实扣 " + actual + " 积分"
                            + (p.reserved() != actual ? "（释放预占差额 " + (p.reserved() - actual) + "）" : ""));
        } else {
            budgetService.release(run.id(), p.reserved());
            repo.appendEvent(run.id(), p.stepId(), EventType.BUDGET_RELEASE.name(), p.taskId(),
                    flowFp(p.taskId(), EventType.BUDGET_RELEASE.name(),
                            p.taskId() + "|release|" + p.reserved()),
                    "未成功，释放预占 " + p.reserved());
        }

        // ---- 文本模型用量 ----
        // 积分是业务计价单位（每环节定额），token 是真实用量，两者分开记、不硬折。
        // 失败也照样记：钱已经花给模型了，不记就对不上账。
        ResultEnvelope.Usage usage = result.usage();
        if (usage != null && usage.totalTokens() > 0) {
            repo.addLlmTokens(run.id(), usage.totalTokens());
            String detail = String.format("%s calls=%d in=%d out=%d total=%d",
                    usage.mainModel().isBlank() ? "llm" : usage.mainModel(),
                    usage.calls(), usage.tokensIn(), usage.tokensOut(), usage.totalTokens());
            String usageFp = AgentDispatcher.fingerprint(p.taskId() + "|llm|" + usage.totalTokens());
            if (!repo.eventExists(p.taskId(), EventType.LLM_USAGE.name(), usageFp)) {
                repo.appendEvent(run.id(), p.stepId(), EventType.LLM_USAGE.name(), p.taskId(), usageFp, detail);
            }
        }
    }

    /**
     * 环节输入：从项目取选题、题材、画风、集数，塞进信封带给 Agent。
     * 项目不存在就给空表——不让「查不到项目」阻断整条链，Agent 会按空输入降级。
     */
    private Map<String, String> variablesOf(RunRepository.RunRow run) {
        Map<String, String> vars = new LinkedHashMap<>();
        projects.find(run.projectId()).ifPresent(p -> {
            vars.put("topic", blankIfNull(p.topic()));
            vars.put("genre", blankIfNull(p.genre()));
            vars.put("artStyle", blankIfNull(p.artStyle()));
            vars.put("episodeCount", String.valueOf(p.episodeCount()));
            vars.put("budgetPerEpisode", String.valueOf(p.budgetPerEpisode()));
        });
        // 跨阶段取产物：一个 run 只跑一个阶段，下游阶段要读上游那份数据，
        // 所以把「同项目、上一阶段、最近一次跑成功」的运行号带给 agent。
        // 不带这个，BOARD 的资产登记、MEDIA 的镜头清单都只能吃 mock 占位。
        Stage currentStage = Stage.valueOf(run.stage());
        Stage prev = currentStage.previous();
        if (prev != null) {
            repo.findLatestSucceededRun(run.projectId(), prev.name())
                    .ifPresent(up -> vars.put("upstreamRunNo", up.runNo()));
        }
        if (currentStage == Stage.MEDIA) {
            repo.findLatestSucceededRun(run.projectId(), Stage.STORY.name())
                    .ifPresent(story -> vars.put("storyRunNo", story.runNo()));
        }
        return vars;
    }

    private static String blankIfNull(String s) {
        return s == null ? "" : s;
    }

    /**
     * 资金流水事件的幂等键。
     *
     * 预占/实扣/释放是「动作」，不是「状态」——同一个 task 下可以合法地发生多次
     * （预占 → 恢复时释放 → 再预占 → 再实扣）。而 wf_event 对
     * (task_id, event_type, payload_fp) 有唯一约束，用固定 fp 记第二次就会撞约束、
     * 让整个派发事务回滚，前端表现成「点继续跑没有任何反应」。
     *
     * 这里把「该 task 该类型已有几条」拼进 fp，保证每次落一条独立流水；
     * 状态类事件（DISPATCH/SUCCEED/LLM_USAGE）仍用固定 fp + eventExists 去重，语义不变。
     */
    private String flowFp(String taskId, String type, String payload) {
        return AgentDispatcher.fingerprint(payload + "|n" + repo.countEvents(taskId, type));
    }

    /** 一步的媒体计划：预占多少、要不要真下单。非媒体环节只按 DAG 里的定额。 */
    private record MediaPlan(int reserve, GatewayCall gatewayCall, String note) {
    }

    /** 下单参数。seconds 是**单镜**秒数，下单时按 镜数×单镜秒数 折算成总秒数传给网关。 */
    private record GatewayCall(String channel, int count, double secondsPerShot) {

        double totalSeconds() {
            return secondsPerShot * Math.max(1, count);
        }
    }

    private MediaPlan planMedia(RunRepository.RunRow run, String stepKey) {
        return switch (stepKey) {
            // 只报价，不下单、不预占：这一步就是用来告诉你整集要多少钱
            case "media.estimate" -> {
                int quoted = gateway.estimate(run.runNo(), 1, SHOTS_PER_EPISODE);
                yield new MediaPlan(0, null, "整集预估 " + quoted + " 积分（仅报价，不预占不扣费）");
            }
            // 样片先出 2 镜，确认过才全量
            case "media.sample" -> new MediaPlan(
                    gateway.quote(run.runNo(), "VIDEO", SAMPLE_SHOTS, SHOT_SECONDS),
                    new GatewayCall("VIDEO", SAMPLE_SHOTS, SHOT_SECONDS), "样片 " + SAMPLE_SHOTS + " 镜");
            case "media.render" -> new MediaPlan(
                    gateway.quote(run.runNo(), "VIDEO", SHOTS_PER_EPISODE, SHOT_SECONDS),
                    new GatewayCall("VIDEO", SHOTS_PER_EPISODE, SHOT_SECONDS), "全量 " + SHOTS_PER_EPISODE + " 镜");
            case "media.audio" -> new MediaPlan(
                    gateway.quote(run.runNo(), "AUDIO", 1, SHOTS_PER_EPISODE * SHOT_SECONDS),
                    new GatewayCall("AUDIO", 1, SHOTS_PER_EPISODE * SHOT_SECONDS), "配音与字幕");
            case "media.edit" -> new MediaPlan(
                    gateway.quote(run.runNo(), "EDIT", SHOTS_PER_EPISODE, 0),
                    new GatewayCall("EDIT", SHOTS_PER_EPISODE, 0), "剪辑合成 " + SHOTS_PER_EPISODE + " 镜");
            default -> {
                DagNode node = nodeOrDefault(stepKey);
                yield new MediaPlan(node == null ? 0 : node.credit(), null, "");
            }
        };
    }

    /** 按当前运行的阶段取节点定额；取不到就按 0 处理（node() 找不到会抛，这里用 index 查）。 */
    private DagNode nodeOrDefault(String stepKey) {
        for (Stage stage : Stage.values()) {
            DagNode n = registry.get(stage).index().get(stepKey);
            if (n != null) {
                return n;
            }
        }
        return null;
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
                // READY 事件也要幂等：状态被人工重置重跑时，这条会再次触发
                String readyTaskId = "sys-" + step.stepKey() + "-" + step.revisionNo();
                String readyFp = AgentDispatcher.fingerprint(
                        run.runNo() + "|ready|" + step.stepKey() + "|" + step.revisionNo());
                if (!repo.eventExists(readyTaskId, EventType.READY.name(), readyFp)) {
                    repo.appendEvent(run.id(), step.id(), EventType.READY.name(), readyTaskId, readyFp, null);
                }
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
        repo.updateRunStatus(run.id(), computeStatus(steps));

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
        return new ApiResponse.RunDetail(run.runNo(), run.projectId(), run.stage(), run.status(),
                run.budgetCredit(), run.spentCredit(), dag.gateCount(), briefs(steps, dag), artifacts);
    }

    public List<RunRepository.RunRow> listRuns() {
        return repo.listRuns();
    }

    /** 预算快照：上限 / 已预占 / 已实扣 / 刹车状态。 */
    public BudgetService.Budget budget(String runNo) {
        RunRepository.RunRow run = mustFindRun(runNo);
        return budgetService.read(run.id());
    }

    /** 调高预算上限并解除刹车。 */
    @Transactional
    public BudgetService.Budget raiseBudget(String runNo, int limitCredit) {
        RunRepository.RunRow run = mustFindRun(runNo);
        if (limitCredit <= 0) {
            throw new ApiError(400, "limitCredit 必须大于 0");
        }
        BudgetService.Budget after = budgetService.raise(run.id(), limitCredit);
        // 调额也要留痕。wf_event.step_id 非空，挂到「费用预估」这个环节上最贴近语义；
        // 没有该环节（非媒体阶段）就挂到第一个环节，备注里写明是预算变更。
        long anchorStepId = repo.findStep(run.id(), "media.estimate")
                .or(() -> repo.listSteps(run.id()).stream().findFirst())
                .map(RunRepository.StepRow::id)
                .orElseThrow(() -> new ApiError(409, "这个运行还没有任何环节"));
        repo.appendEvent(run.id(), anchorStepId, EventType.BUDGET_TOPUP.name(),
                "budget-" + run.runNo(),
                AgentDispatcher.fingerprint(runNo + "|topup|" + limitCredit),
                "预算上限调到 " + limitCredit);
        return after;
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
