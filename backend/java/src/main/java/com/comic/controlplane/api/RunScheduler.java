package com.comic.controlplane.api;

import jakarta.annotation.PreDestroy;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.stereotype.Service;

import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * 运行调度器：把「一次派发跑到人工门」这件事从 HTTP 请求里挪到后台线程。
 *
 * 口径：
 *  - 同一运行同时只能有一个推进任务在跑（重入直接丢弃，不排队），避免两次派发交叉推进同一条链；
 *  - 派发本身已经会连续执行所有 READY 环节，跑到没人可跑为止（遇门、刹车、失败、全完成）；
 *  - 触发点只有三个：新建运行、人工门决策、调高预算。其余情况一律靠人工调 dispatch。
 *
 * 为什么不用 @Scheduled 轮询：轮询会把「谁在跑」变成靠时间猜；这里改成事件驱动，
 * 触发一次就推进一次，停下来的原因写在事件里，可查。
 */
@Service
public class RunScheduler {

    private static final Logger log = LoggerFactory.getLogger(RunScheduler.class);

    private final ObjectProvider<RunService> runService;
    private final Set<String> inFlight = ConcurrentHashMap.newKeySet();
    private final ExecutorService pool;

    public RunScheduler(ObjectProvider<RunService> runService) {
        this.runService = runService;
        AtomicInteger seq = new AtomicInteger();
        this.pool = Executors.newFixedThreadPool(2, r -> {
            Thread t = new Thread(r, "run-scheduler-" + seq.incrementAndGet());
            t.setDaemon(true);
            return t;
        });
    }

    /**
     * 触发一次推进。同一运行已在推进中则直接返回 false，不排队、不重复跑。
     * 返回 true 只代表「已提交到线程池」，不代表跑成功。
     */
    public boolean trigger(String runNo) {
        if (runNo == null || runNo.isBlank()) {
            return false;
        }
        if (!inFlight.add(runNo)) {
            log.debug("[scheduler] {} 正在推进，跳过本次触发", runNo);
            return false;
        }
        pool.submit(() -> {
            long t0 = System.currentTimeMillis();
            try {
                ApiResponse.DispatchData data = runService.getObject().dispatch(runNo);
                log.info("[scheduler] {} 推进 {} 步 -> {}（下一步 {}，耗时 {}ms）",
                        runNo, data.dispatched(), data.status(), data.next(),
                        System.currentTimeMillis() - t0);
            } catch (ApiError e) {
                // 预算刹车、门状态不对这类是「正常停下」，不当作故障
                log.info("[scheduler] {} 停下：{}", runNo, e.getMessage());
            } catch (Exception e) {
                log.warn("[scheduler] {} 推进异常", runNo, e);
            } finally {
                inFlight.remove(runNo);
            }
        });
        return true;
    }

    /** 该运行当前是否有推进任务在跑。前端轮询时可以用它判断「还要等」。 */
    public boolean isRunning(String runNo) {
        return inFlight.contains(runNo);
    }

    @PreDestroy
    void shutdown() {
        pool.shutdownNow();
    }
}
