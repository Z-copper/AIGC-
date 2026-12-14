package com.comic.controlplane.repo;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Optional;

/**
 * 状态库读写。所有写操作由 Service 在同一事务里调用。
 * 约定：wf_step 的状态只能由 Service 依据事件推进，这里只提供最朴素的读写。
 */
@Repository
public class RunRepository {

    private static final Logger log = LoggerFactory.getLogger(RunRepository.class);

    private final JdbcTemplate jdbc;

    public RunRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public record RunRow(long id, String runNo, long projectId, String stage,
                         String status, int budgetCredit, int spentCredit) {
    }

    public record StepRow(long id, long runId, String stepKey, String state,
                          int revisionNo, boolean gate, String idempotencyKey) {
    }

    public record EventRow(long seq, String stepKey, String type, String taskId, String fp, String remark) {
    }

    public record ArtifactRow(String stepKey, String artifactType, String refUri, int version, String contentFp) {
    }

    private static final RowMapper<RunRow> RUN_MAPPER = (rs, i) -> new RunRow(
            rs.getLong("id"), rs.getString("run_no"), rs.getLong("project_id"),
            rs.getString("stage"), rs.getString("status"),
            rs.getInt("budget_credit"), rs.getInt("spent_credit"));

    private static final RowMapper<StepRow> STEP_MAPPER = (rs, i) -> new StepRow(
            rs.getLong("id"), rs.getLong("run_id"), rs.getString("step_key"),
            rs.getString("state"), rs.getInt("revision_no"),
            rs.getInt("is_gate") == 1, rs.getString("idempotency_key"));

    // ---------- 运行 ----------

    public long insertRun(String runNo, long projectId, String stage, int budgetCredit) {
        jdbc.update("INSERT INTO wf_run(run_no, project_id, stage, status, budget_credit, spent_credit) "
                + "VALUES(?,?,?,'READY',?,0)", runNo, projectId, stage, budgetCredit);
        return jdbc.queryForObject("SELECT id FROM wf_run WHERE run_no=?", Long.class, runNo);
    }

    public void insertBudgetToken(long runId, int limitCredit) {
        jdbc.update("INSERT INTO budget_token(run_id, limit_credit, reserved_credit, actual_credit, brake_status, version) "
                + "VALUES(?,?,0,0,'OPEN',0)", runId, limitCredit);
    }

    public Optional<RunRow> findRun(String runNo) {
        return jdbc.query("SELECT r.id, r.run_no, r.project_id, r.stage, r.status, "
                        + "COALESCE(b.limit_credit, r.budget_credit) AS budget_credit, r.spent_credit "
                        + "FROM wf_run r LEFT JOIN budget_token b ON b.run_id=r.id AND b.is_deleted=0 "
                        + "WHERE r.run_no=? AND r.is_deleted=0", RUN_MAPPER, runNo)
                .stream().findFirst();
    }

    /**
     * 同项目同阶段最近一次跑成功的运行。
     *
     * 用于跨阶段取上游产物：一个 run 只跑一个阶段，BOARD 阶段的「登记角色场景道具」
     * 需要 STORY 阶段产出的角色/场景/道具清单，那是另一个 run 的产物。
     * 以前这里没接线，导致下游环节拿不到任何上游数据，只能吃 mock 占位。
     */
    public Optional<RunRow> findLatestSucceededRun(long projectId, String stage) {
        return jdbc.query("SELECT * FROM wf_run WHERE project_id=? AND stage=? AND status='SUCCEEDED'"
                                + " AND is_deleted=0 ORDER BY id DESC LIMIT 1",
                        RUN_MAPPER, projectId, stage)
                .stream().findFirst();
    }

    public List<RunRow> listRuns() {
        return jdbc.query("SELECT r.id, r.run_no, r.project_id, r.stage, r.status, "
                + "COALESCE(b.limit_credit, r.budget_credit) AS budget_credit, r.spent_credit "
                + "FROM wf_run r LEFT JOIN budget_token b ON b.run_id=r.id AND b.is_deleted=0 "
                + "WHERE r.is_deleted=0 ORDER BY r.id DESC LIMIT 50", RUN_MAPPER);
    }

    public int countRunsByPrefix(String prefix) {
        Integer n = jdbc.queryForObject("SELECT COUNT(*) FROM wf_run WHERE run_no LIKE ?",
                Integer.class, prefix + "%");
        return n == null ? 0 : n;
    }

    /**
     * 只更新运行状态。
     * 花费由 BudgetService.addSpent 单独累加，这里不要回写 spent——
     * 否则会拿派发开始时的旧值把刚结算的钱覆盖掉。
     */
    public void updateRunStatus(long runId, String status) {
        jdbc.update("UPDATE wf_run SET status=? WHERE id=?", status, runId);
    }

    // ---------- 步骤 ----------

    public void insertStep(long runId, String stepKey, String state, boolean gate) {
        jdbc.update("INSERT INTO wf_step(run_id, step_key, state, revision_no, is_gate) VALUES(?,?,?,0,?)",
                runId, stepKey, state, gate ? 1 : 0);
    }

    public List<StepRow> listSteps(long runId) {
        return jdbc.query("SELECT * FROM wf_step WHERE run_id=? AND is_deleted=0 ORDER BY id", STEP_MAPPER, runId);
    }

    public Optional<StepRow> findStep(long runId, String stepKey) {
        return jdbc.query("SELECT * FROM wf_step WHERE run_id=? AND step_key=? AND is_deleted=0",
                STEP_MAPPER, runId, stepKey).stream().findFirst();
    }

    public void updateStep(long stepId, String state, int revisionNo, String idempotencyKey) {
        jdbc.update("UPDATE wf_step SET state=?, revision_no=?, idempotency_key=? WHERE id=?",
                state, revisionNo, idempotencyKey, stepId);
    }

    public void markStepReady(long stepId) {
        jdbc.update("UPDATE wf_step SET state='READY' WHERE id=? AND state='PENDING'", stepId);
    }

    // ---------- 事件 ----------

    public long nextSeq(long runId) {
        Long max = jdbc.queryForObject("SELECT COALESCE(MAX(seq_no),0) FROM wf_event WHERE run_id=?",
                Long.class, runId);
        return (max == null ? 0L : max) + 1;
    }

    public boolean eventExists(String taskId, String type, String fp) {
        Integer n = jdbc.queryForObject("SELECT COUNT(*) FROM wf_event WHERE task_id=? AND event_type=? AND payload_fp=?",
                Integer.class, taskId, type, fp);
        return n != null && n > 0;
    }

    /**
     * 该任务该类型事件已有几条。
     *
     * 资金流水类事件（预占/实扣/释放）是「动作记录」，同一 task 下可以合法地发生多次
     * （预占 → 恢复释放 → 再预占 → 再实扣）。wf_event 上 (task_id, event_type, payload_fp)
     * 有唯一约束，所以这类事件的 fp 必须带上发生序号，否则第二次发生时插入失败，
     * 整个 prepare/dispatch 事务回滚，表现为「点继续跑没有任何反应」。
     */
    public int countEvents(String taskId, String type) {
        Integer n = jdbc.queryForObject("SELECT COUNT(*) FROM wf_event WHERE task_id=? AND event_type=?",
                Integer.class, taskId, type);
        return n == null ? 0 : n;
    }

    public long appendEvent(long runId, long stepId, String type, String taskId, String fp, String remark) {
        long seq = nextSeq(runId);
        // INSERT OR IGNORE：wf_event 上 (task_id, event_type, payload_fp) 是**幂等键**，
        // 重复写入的正确语义是「忽略这次」，不是「报错并让调用方的事务整体回滚」。
        // 以前用普通 INSERT，一旦重复（重置状态重跑、promote 重复触发）就抛
        // SQLITE_CONSTRAINT_UNIQUE，表现成「点继续跑没有任何反应」。
        int inserted = jdbc.update("INSERT OR IGNORE INTO wf_event(run_id, step_id, event_type, task_id, "
                + "payload_fp, seq_no, remark) VALUES(?,?,?,?,?,?,?)",
                runId, stepId, type, taskId, fp, seq, remark);
        if (inserted == 0) {
            log.debug("[event] 幂等命中，忽略重复事件 {} {} {}", type, taskId, fp);
        }
        return seq;
    }

    public List<EventRow> listEvents(long runId, long fromSeq) {
        return jdbc.query("SELECT e.seq_no, s.step_key, e.event_type, e.task_id, e.payload_fp, e.remark "
                        + "FROM wf_event e JOIN wf_step s ON s.id = e.step_id "
                        + "WHERE e.run_id=? AND e.seq_no>=? ORDER BY e.seq_no",
                (rs, i) -> new EventRow(rs.getLong("seq_no"), rs.getString("step_key"),
                        rs.getString("event_type"), rs.getString("task_id"),
                        rs.getString("payload_fp"), rs.getString("remark")),
                runId, fromSeq);
    }

    public Optional<String> lastRemark(long runId, long stepId) {
        return jdbc.query("SELECT remark FROM wf_event WHERE run_id=? AND step_id=? AND remark IS NOT NULL "
                        + "ORDER BY seq_no DESC LIMIT 1",
                (rs, i) -> rs.getString("remark"), runId, stepId).stream().findFirst();
    }

    // ---------- 产物 ----------

    public void insertArtifact(long runId, long stepId, String artifactType, String refUri, String contentFp) {
        Integer version = jdbc.queryForObject(
                "SELECT COALESCE(MAX(version),0) FROM artifact_version WHERE ref_uri=?", Integer.class, refUri);
        int next = (version == null ? 0 : version) + 1;
        jdbc.update("INSERT INTO artifact_version(run_id, step_id, artifact_type, ref_uri, version, content_fp) "
                + "VALUES(?,?,?,?,?,?)", runId, stepId, artifactType, refUri, next, contentFp);
    }

    public List<ArtifactRow> listArtifacts(long runId) {
        return jdbc.query("SELECT s.step_key, a.artifact_type, a.ref_uri, a.version, a.content_fp "
                        + "FROM artifact_version a JOIN wf_step s ON s.id = a.step_id "
                        + "WHERE a.run_id=? AND a.is_deleted=0 ORDER BY a.id",
                (rs, i) -> new ArtifactRow(rs.getString("step_key"), rs.getString("artifact_type"),
                        rs.getString("ref_uri"), rs.getInt("version"), rs.getString("content_fp")),
                runId);
    }

    public Optional<ArtifactRow> latestArtifactOf(long stepId) {
        return jdbc.query("SELECT s.step_key, a.artifact_type, a.ref_uri, a.version, a.content_fp "
                        + "FROM artifact_version a JOIN wf_step s ON s.id = a.step_id "
                        + "WHERE a.step_id=? AND a.is_deleted=0 ORDER BY a.version DESC LIMIT 1",
                (rs, i) -> new ArtifactRow(rs.getString("step_key"), rs.getString("artifact_type"),
                        rs.getString("ref_uri"), rs.getInt("version"), rs.getString("content_fp")),
                stepId).stream().findFirst();
    }

    // ---------- 预算令牌 ----------

    public record BudgetRow(long runId, int limit, int reserved, int actual, int llmTokens,
                            String brake, int version) {
    }

    public Optional<BudgetRow> findBudget(long runId) {
        return jdbc.query("SELECT run_id, limit_credit, reserved_credit, actual_credit, "
                        + "COALESCE(llm_tokens,0) AS llm_tokens, brake_status, version "
                        + "FROM budget_token WHERE run_id=? AND is_deleted=0",
                (rs, i) -> new BudgetRow(rs.getLong("run_id"), rs.getInt("limit_credit"),
                        rs.getInt("reserved_credit"), rs.getInt("actual_credit"),
                        rs.getInt("llm_tokens"), rs.getString("brake_status"), rs.getInt("version")),
                runId).stream().findFirst();
    }

    /** 文本模型 token 累加。积分是业务计价单位，token 是真实用量，两者分开记。 */
    public void addLlmTokens(long runId, int tokens) {
        if (tokens <= 0) {
            return;
        }
        jdbc.update("UPDATE budget_token SET llm_tokens = COALESCE(llm_tokens,0) + ? WHERE run_id=?",
                tokens, runId);
    }

    /** 乐观锁预占：版本对不上就返回 false，由调用方重试。 */
    public boolean tryReserve(long runId, int amount, int expectVersion) {
        return jdbc.update("UPDATE budget_token SET reserved_credit=reserved_credit+?, version=version+1 "
                + "WHERE run_id=? AND version=? AND is_deleted=0 AND brake_status='OPEN'",
                amount, runId, expectVersion) == 1;
    }

    /** 结算：释放预占，累加实扣。 */
    public boolean trySettle(long runId, int reservedDelta, int actualDelta, int expectVersion) {
        return jdbc.update("UPDATE budget_token SET reserved_credit=reserved_credit-?, "
                        + "actual_credit=actual_credit+?, version=version+1 "
                        + "WHERE run_id=? AND version=? AND is_deleted=0",
                reservedDelta, actualDelta, runId, expectVersion) == 1;
    }

    public void setBrake(long runId, String status) {
        jdbc.update("UPDATE budget_token SET brake_status=?, version=version+1 WHERE run_id=?", status, runId);
    }

    public void updateBudgetLimit(long runId, int limit) {
        jdbc.update("UPDATE budget_token SET limit_credit=?, version=version+1 WHERE run_id=?", limit, runId);
        jdbc.update("UPDATE wf_run SET budget_credit=? WHERE id=?", limit, runId);
    }

    public void addSpent(long runId, int delta) {
        jdbc.update("UPDATE wf_run SET spent_credit = spent_credit + ? WHERE id=?", delta, runId);
    }

    // ---------- 人物外观审查 ----------

    public record ReviewRow(String anchorCode, int revisionNo, String decision, String comment, String createTime) {
    }

    /** 同一角色同一轮只允许一条审查结论。 */
    public void insertAssetReview(long runId, String anchorCode, int revisionNo,
                                  String decision, String comment) {
        jdbc.update("INSERT INTO asset_review(run_id, anchor_code, revision_no, decision, comment) "
                        + "VALUES(?,?,?,?,?) ON CONFLICT(run_id, anchor_code, revision_no) DO UPDATE SET "
                        + "decision=excluded.decision, comment=excluded.comment, create_time=CURRENT_TIMESTAMP",
                runId, anchorCode, revisionNo, decision, comment);
    }

    /**
     * 取某一轮的审查结论。
     * 不跨轮沿用：定妆图重出后，角色可能已经变了，旧结论不能代表这一轮。
     */
    public List<ReviewRow> reviewsAtRevision(long runId, int revisionNo) {
        return jdbc.query("SELECT anchor_code, revision_no, decision, comment, create_time FROM asset_review "
                        + "WHERE run_id=? AND revision_no=? ORDER BY anchor_code",
                (rs, i) -> new ReviewRow(rs.getString("anchor_code"), rs.getInt("revision_no"),
                        rs.getString("decision"), rs.getString("comment"), rs.getString("create_time")),
                runId, revisionNo);
    }
}
