package com.comic.controlplane.repo;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

import java.util.List;

/**
 * 管理端只读查询：判据、对账、运行审计。
 *
 * 这里只有读。管理端页面是治理视图，一期不提供改判据/改预算的写入口——
 * 判据来自 Python 侧代码（judges/rules.py），在这里改库会跟代码对不上，
 * 那才是真正的「假数据」。要改判据就改代码再重新种子化。
 */
@Repository
public class AdminRepository {

    private final JdbcTemplate jdbc;

    public AdminRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    // ---------- 质量规矩 ----------

    public record JudgeRule(String ruleCode, String scope, String severity,
                            String incidentRef, String fixHint) {
    }

    private static final RowMapper<JudgeRule> RULE_MAPPER = (rs, i) -> new JudgeRule(
            rs.getString("rule_code"), rs.getString("scope"), rs.getString("severity"),
            rs.getString("incident_ref"), rs.getString("fix_hint"));

    public List<JudgeRule> judgeRules() {
        return jdbc.query("""
                SELECT rule_code, scope, severity, incident_ref, fix_hint
                  FROM judge_rule
                 WHERE is_deleted = 0
                 ORDER BY scope, rule_code
                """, RULE_MAPPER);
    }

    public int judgeRuleCount() {
        Integer n = jdbc.queryForObject("SELECT COUNT(*) FROM judge_rule WHERE is_deleted = 0", Integer.class);
        return n == null ? 0 : n;
    }

    // ---------- 对账 ----------

    public record ReconcileRow(String runNo, String stage, String status,
                               int estTotal, int actualTotal, int diff, String diffDetail, String createTime) {
    }

    private static final RowMapper<ReconcileRow> RECON_MAPPER = (rs, i) -> new ReconcileRow(
            rs.getString("run_no"), rs.getString("stage"), rs.getString("status"),
            rs.getInt("est_total"), rs.getInt("actual_total"), rs.getInt("diff"),
            rs.getString("diff_detail"), rs.getString("create_time"));

    /** 对账记录挂在运行上，所以 join wf_run 取 run_no 与阶段。 */
    public List<ReconcileRow> reconciles(int limit) {
        return jdbc.query("""
                SELECT r.run_no, r.stage, r.status,
                       rr.est_total, rr.actual_total, rr.diff, rr.diff_detail, rr.create_time
                  FROM reconcile_record rr
                  JOIN wf_run r ON r.id = rr.run_id
                 WHERE rr.is_deleted = 0
                 ORDER BY rr.create_time DESC
                 LIMIT ?
                """, RECON_MAPPER, limit);
    }

    // ---------- 运行审计 ----------

    public record AuditRun(long id, String runNo, String stage, String status,
                           int budgetCredit, int spentCredit, int stepsTotal,
                           int failedSteps, int escalatedSteps, int revisedSteps, String createTime) {
    }

    private static final RowMapper<AuditRun> AUDIT_MAPPER = (rs, i) -> new AuditRun(
            rs.getLong("id"), rs.getString("run_no"), rs.getString("stage"), rs.getString("status"),
            rs.getInt("budget_credit"), rs.getInt("spent_credit"), rs.getInt("steps_total"),
            rs.getInt("failed_steps"), rs.getInt("escalated_steps"), rs.getInt("revised_steps"),
            rs.getString("create_time"));

    /**
     * 审计列表：每次运行 + 三类异常计数。
     * 计数用子查询而不是 join group by——一张运行的步骤数是几十条，两个数量级，
     * 子查询更好读，也不会因为多表 join 把行数搞错。
     */
    public List<AuditRun> auditRuns(int limit) {
        return jdbc.query("""
                SELECT r.id, r.run_no, r.stage, r.status, r.budget_credit, r.spent_credit,
                       (SELECT COUNT(*) FROM wf_step s WHERE s.run_id = r.id AND s.is_deleted = 0) AS steps_total,
                       (SELECT COUNT(*) FROM wf_step s WHERE s.run_id = r.id AND s.state = 'FAILED') AS failed_steps,
                       (SELECT COUNT(*) FROM wf_step s WHERE s.run_id = r.id AND s.state = 'ESCALATED') AS escalated_steps,
                       (SELECT COUNT(*) FROM wf_step s WHERE s.run_id = r.id AND s.revision_no > 0) AS revised_steps,
                       r.create_time
                  FROM wf_run r
                 WHERE r.is_deleted = 0
                 ORDER BY r.create_time DESC
                 LIMIT ?
                """, AUDIT_MAPPER, limit);
    }

    public record StepFault(String stepKey, String state, int revisionNo, boolean gate) {
    }

    private static final RowMapper<StepFault> FAULT_MAPPER = (rs, i) -> new StepFault(
            rs.getString("step_key"), rs.getString("state"), rs.getInt("revision_no"),
            rs.getInt("is_gate") == 1);

    /** 某次运行里出过问题的环节，供审计页展开看。 */
    public List<StepFault> faultsOf(String runNo) {
        return jdbc.query("""
                SELECT s.step_key, s.state, s.revision_no, s.is_gate
                  FROM wf_step s
                  JOIN wf_run r ON r.id = s.run_id
                 WHERE r.run_no = ?
                   AND s.is_deleted = 0
                   AND (s.state IN ('FAILED', 'ESCALATED') OR s.revision_no > 0)
                 ORDER BY s.step_key
                """, FAULT_MAPPER, runNo);
    }
}
