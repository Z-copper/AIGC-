package com.comic.controlplane.budget;

import com.comic.controlplane.api.common.ApiError;
import com.comic.controlplane.repo.RunRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * 预算令牌：预占 → 实扣 → 释放。
 *
 * 口径：
 *  - 派发前先预占，预占额从上限里扣（上限 - 已预占 - 已实扣 >= 需要，否则刹车）；
 *  - 跑成功按实扣结算：释放预占、累加实扣，并把 wf_run.spent_credit 同步过去；
 *  - 跑失败或只报价不生成，释放预占，不动实扣。
 *
 * 并发用 version 乐观锁；SQLite 连接池收敛为 1，实际是串行的，重试上限只是兜底。
 */
@Service
public class BudgetService {

    private static final int RETRIES = 3;

    private final RunRepository repo;
    private final TransactionTemplate tx;

    public BudgetService(RunRepository repo, TransactionTemplate tx) {
        this.repo = repo;
        this.tx = tx;
    }

    public record Budget(int limit, int reserved, int actual, int llmTokens, String brake) {
        public int left() {
            return limit - reserved - actual;
        }
    }

    public Budget read(long runId) {
        RunRepository.BudgetRow row = repo.findBudget(runId)
                .orElseThrow(() -> new ApiError(500, "这个运行没有预算令牌: " + runId));
        return new Budget(row.limit(), row.reserved(), row.actual(), row.llmTokens(), row.brake());
    }

    /** 预占。余额不够会把刹车状态置 BRAKED 并抛 409，绝不超支硬跑。 */
    @Transactional
    public int reserve(long runId, int need) {
        if (need <= 0) {
            return 0;
        }
        for (int i = 0; i < RETRIES; i++) {
            RunRepository.BudgetRow row = repo.findBudget(runId)
                    .orElseThrow(() -> new ApiError(500, "这个运行没有预算令牌: " + runId));
            if (!"OPEN".equals(row.brake())) {
                throw new ApiError(409, "预算已刹车（" + row.brake() + "），先把上限调上去再跑");
            }
            int left = row.limit() - row.reserved() - row.actual();
            if (left < need) {
                repo.setBrake(runId, "BRAKED");
                throw new ApiError(409, "预算不够：这一步要 " + need + "，只剩 " + left
                        + "（上限 " + row.limit() + "，已预占 " + row.reserved() + "，已实扣 " + row.actual() + "）");
            }
            if (repo.tryReserve(runId, need, row.version())) {
                return need;
            }
        }
        throw new ApiError(409, "预占失败：预算令牌被并发修改，重试几次仍冲突");
    }

    /** 结算：把预占换成实扣。actual 可以小于 reserved（差额自动释放）。 */
    @Transactional
    public void settle(long runId, int reserved, int actual) {
        if (reserved <= 0 && actual <= 0) {
            return;
        }
        for (int i = 0; i < RETRIES; i++) {
            RunRepository.BudgetRow row = repo.findBudget(runId)
                    .orElseThrow(() -> new ApiError(500, "这个运行没有预算令牌: " + runId));
            if (repo.trySettle(runId, reserved, Math.max(0, actual), row.version())) {
                if (actual > 0) {
                    repo.addSpent(runId, actual);
                }
                return;
            }
        }
        throw new ApiError(409, "结算失败：预算令牌被并发修改，重试几次仍冲突");
    }

    /** 释放预占，不动实扣。 */
    @Transactional
    public void release(long runId, int reserved) {
        settle(runId, reserved, 0);
    }

    /**
     * 调高上限并解除刹车。
     * 刹车不是死锁：钱不够就停下等人工加额度，加完接着跑。
     */
    @Transactional
    public Budget raise(long runId, int newLimit) {
        RunRepository.BudgetRow row = repo.findBudget(runId)
                .orElseThrow(() -> new ApiError(500, "这个运行没有预算令牌: " + runId));
        if (newLimit < row.reserved() + row.actual()) {
            throw new ApiError(400, "新上限不能低于已用的 " + (row.reserved() + row.actual())
                    + "（已预占 " + row.reserved() + "，已实扣 " + row.actual() + "）");
        }
        repo.updateBudgetLimit(runId, newLimit);
        if (!"OPEN".equals(row.brake()) && newLimit - row.reserved() - row.actual() > 0) {
            repo.setBrake(runId, "OPEN");
        }
        return read(runId);
    }

    /**
     * 在独立事务里打刹车。
     *
     * 预占失败时 reserve 会先置 BRAKED 再抛 409，但调用方若把整次派发包在事务里，
     * 异常会把刹车状态一起回滚掉——结果钱不够却显示「没刹车」，下次又硬冲一遍。
     * 所以由派发方在事务结束后单独调这里补一刀。
     */
    public void brakeNow(long runId) {
        tx.executeWithoutResult(s -> repo.setBrake(runId, "BRAKED"));
    }
}
