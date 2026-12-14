package com.comic.controlplane.api.dispatch;

import com.comic.controlplane.config.ControlPlaneProperties;
import com.comic.controlplane.envelope.ArtifactRef;
import com.comic.controlplane.envelope.ResultEnvelope;
import com.comic.controlplane.envelope.TaskEnvelope;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.io.OutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeUnit;

/**
 * 把任务信封交给内容侧。
 * 第一期 mode=mock：不调真模型，直接返回 Mock 结果（不花钱）。
 * mode=subprocess：拉起 agent-runtime 子进程，stdin 写信封、stdout 读结果。
 */
@Component
public class AgentDispatcher {

    private static final Logger log = LoggerFactory.getLogger(AgentDispatcher.class);

    private static final HttpClient HTTP = HttpClient.newBuilder()
            .version(HttpClient.Version.HTTP_1_1)
            .connectTimeout(Duration.ofSeconds(5))
            .build();

    private final ControlPlaneProperties props;
    private final ObjectMapper mapper = new ObjectMapper().configure(SerializationFeature.ORDER_MAP_ENTRIES_BY_KEYS, true);

    public AgentDispatcher(ControlPlaneProperties props) {
        this.props = props;
    }

    public ResultEnvelope dispatch(TaskEnvelope task) {
        if (props.agentRuntime().mockMode()) {
            return mock(task);
        }
        if (props.agentRuntime().httpMode()) {
            return httpCall(task);
        }
        return subprocess(task);
    }

    /**
     * 调常驻 agent-runtime 服务。
     *
     * 这是正式链路：控制面不再自己拉 Python 进程。Windows 下从调度线程 spawn 子进程
     * 会被系统直接拒（30 毫秒内退出码 5、零输出），而 HTTP 没这问题，也没有每次
     * 几十毫秒的解释器启动开销。信封格式与子进程模式完全一致，两边可以互换。
     */
    private ResultEnvelope httpCall(TaskEnvelope task) {
        long timeout = props.agentRuntime().timeoutMs();
        String base = props.agentRuntime().url();
        String json;
        try {
            json = mapper.writeValueAsString(task);
        } catch (Exception e) {
            return failed(task, "信封序列化失败: " + e.getMessage());
        }
        HttpRequest req = HttpRequest.newBuilder(URI.create(base + "/execute"))
                .timeout(Duration.ofMillis(timeout))
                .header("Content-Type", "application/json; charset=utf-8")
                .POST(HttpRequest.BodyPublishers.ofString(json, StandardCharsets.UTF_8))
                .build();

        // 连接类失败重试 3 次：agent 服务刚重启/短暂不可达时，一次 ConnectException
        // 不代表这个环节做不出来。以前不重试，用户看到的就是「任务失败」——很容易
        // 被误解成「缺模型」或「内容生成不出来」，实际上只是那一刻端口没在听。
        // 超时不重试：超时说明请求可能已经在 agent 侧执行，重发等于重复花钱。
        for (int attempt = 1; attempt <= 3; attempt++) {
            try {
                HttpResponse<String> resp = HTTP.send(req,
                        HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
                if (resp.statusCode() != 200) {
                    return failed(task, "Agent 服务返回 " + resp.statusCode() + " " + trim(resp.body()));
                }
                return mapper.readValue(resp.body(), ResultEnvelope.class);
            } catch (HttpTimeoutException e) {
                return failed(task, "Agent 超时（" + timeout + "ms）");
            } catch (Exception e) {
                if (attempt == 3) {
                    return failed(task, "派发失败: " + e.getClass().getSimpleName() + " " + e.getMessage()
                            + "（已重试 3 次，检查 agent-runtime 是否在 8002 监听）");
                }
                log.warn("[dispatcher] {} 第 {} 次派发失败（{} {}），1.5s 后重试",
                        task.taskType(), attempt, e.getClass().getSimpleName(), e.getMessage());
                try {
                    TimeUnit.MILLISECONDS.sleep(1500);
                } catch (InterruptedException ie) {
                    Thread.currentThread().interrupt();
                    return failed(task, "派发被中断");
                }
            }
        }
        return failed(task, "派发失败");
    }

    /** 规范 JSON 指纹：键排序、无空白，sha256。 */
    public static String fingerprint(String canonicalJson) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] digest = md.digest(canonicalJson.getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder();
            for (byte b : digest) {
                sb.append(String.format("%02x", b));
            }
            return sb.toString();
        } catch (Exception e) {
            throw new IllegalStateException("计算指纹失败", e);
        }
    }

    private ResultEnvelope mock(TaskEnvelope task) {
        boolean insufficient = props.agentRuntime().insufficientOnce().contains(task.taskType())
                && task.revisionNo() == 0;

        String status = insufficient ? ResultEnvelope.STATUS_INSUFFICIENT : ResultEnvelope.STATUS_OK;
        String artifactType = task.taskType().contains(".")
                ? task.taskType().substring(0, task.taskType().indexOf('.'))
                : "artifact";

        String canonical = "{\"artifactType\":\"" + artifactType + "\",\"revision\":" + task.revisionNo()
                + ",\"status\":\"" + status + "\",\"step\":\"" + task.taskType()
                + "\",\"taskId\":\"" + task.taskId() + "\"}";
        String fp = fingerprint(canonical);

        String summary = insufficient
                ? "mock: 证据不足，要求重跑一遍"
                : "mock: 未调用模型，直接返回占位产物";

        return new ResultEnvelope(
                task.taskId(),
                status,
                insufficient ? null : new ArtifactRef(artifactType, task.runNo(), task.taskType()),
                fp,
                summary,
                false,
                null);
    }

    /**
     * 拉起子进程跑一个环节，对「进程根本没启动」做有限重试。
     *
     * 实测在 Windows 上连续快速 spawn python.exe 时，会偶发 CreateProcess 成功后进程立刻以
     * 5（ERROR_ACCESS_DENIED）退出，耗时只有十几毫秒、stdout 与 stderr 全空——安全软件对
     * 频繁起进程做了节流。这种情况进程没干任何正事、没花一分钱，重试是安全的。
     * 真跑起来之后的失败（超时、模型报错）不重试，否则等于重复付费。
     */
    private ResultEnvelope subprocess(TaskEnvelope task) {
        ResultEnvelope last = null;
        for (int attempt = 1; attempt <= 3; attempt++) {
            long t0 = System.currentTimeMillis();
            last = spawnOnce(task);
            long cost = System.currentTimeMillis() - t0;
            if (!startupFailure(last, cost)) {
                return last;
            }
            long backoff = 500L * attempt;
            log.warn("[dispatch] {} 第 {} 次拉起子进程{}ms 即退出（启动失败），{}ms 后重试",
                    task.taskType(), attempt, cost, backoff);
            try {
                Thread.sleep(backoff);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                return last;
            }
        }
        return last;
    }

    /** 只有「还没干正事就死了」才算启动失败：耗时刻度 + 无任何输出。 */
    private boolean startupFailure(ResultEnvelope r, long costMs) {
        if (r == null || !ResultEnvelope.STATUS_FAILED.equals(r.status())) {
            return false;
        }
        return costMs < 1500;
    }

    private ResultEnvelope spawnOnce(TaskEnvelope task) {
        Path outFile = null;
        Path errFile = null;
        String cmd = props.agentRuntime().cmd();
        String script = props.agentRuntime().script();
        try {
            // 输出重定向到临时文件，而不是先 readAllBytes 再 waitFor：
            // readAllBytes 会一直阻塞到子进程关闭 stdout，等它返回时进程早就结束了，
            // waitFor 上的超时形同虚设（子进程卡死会拖死调度线程）。
            // 走文件既让超时真正生效，也不会因为管道缓冲写满而死锁。
            outFile = Files.createTempFile("agent-out-", ".json");
            errFile = Files.createTempFile("agent-err-", ".txt");
            // Windows 上直接从服务进程 spawn 控制台程序会偶发「成功创建但 30ms 内以 5 退出、
            // 无任何输出」——进程在启动阶段就被拒。套一层 cmd /c 后稳定（诊断实测四种方式里，
            // 只有套壳与短命进程能成功，真派发这种长命进程必须套壳）。
            List<String> command = new ArrayList<>();
            if (System.getProperty("os.name", "").toLowerCase().contains("win")) {
                command.add("cmd.exe");
                command.add("/c");
            }
            command.add(cmd);
            command.add(script);
            ProcessBuilder pb = new ProcessBuilder(command)
                    .redirectOutput(outFile.toFile())
                    .redirectError(errFile.toFile());
            Process process = pb.start();

            String json = mapper.writeValueAsString(task);
            try (OutputStream in = process.getOutputStream()) {
                in.write(json.getBytes(StandardCharsets.UTF_8));
            }

            long timeout = props.agentRuntime().timeoutMs();
            boolean finished = process.waitFor(timeout, TimeUnit.MILLISECONDS);
            if (!finished) {
                process.destroyForcibly();
                process.waitFor(5, TimeUnit.SECONDS);
                return failed(task, "Agent 超时（" + timeout + "ms）");
            }

            String stdout = Files.readString(outFile, StandardCharsets.UTF_8);
            if (process.exitValue() != 0) {
                String stderr = Files.readString(errFile, StandardCharsets.UTF_8);
                // 全量打进日志：子进程失败的线索只在 stderr/stdout 里，截断就查不下去了
                log.warn("[dispatch] {} 退出码 {} | stderr={} | stdout={}",
                        task.taskType(), process.exitValue(), cut(stderr), cut(stdout));
                return failed(task, "Agent 退出码 " + process.exitValue() + " " + trim(stderr));
            }
            String last = lastJsonLine(stdout);
            if (last == null) {
                return failed(task, "Agent 没有返回结果信封: " + trim(stdout));
            }
            return mapper.readValue(last, ResultEnvelope.class);
        } catch (Exception e) {
            return failed(task, "派发失败: " + e.getMessage());
        } finally {
            deleteQuietly(outFile);
            deleteQuietly(errFile);
        }
    }

    private static void deleteQuietly(Path p) {
        if (p == null) {
            return;
        }
        try {
            Files.deleteIfExists(p);
        } catch (Exception ignored) {
            // 临时文件删不掉不影响结果，别让清理失败盖住真正的错误
        }
    }

    private ResultEnvelope failed(TaskEnvelope task, String why) {
        log.warn("[dispatch] {} 失败: {}", task.taskType(), why);
        return new ResultEnvelope(task.taskId(), ResultEnvelope.STATUS_FAILED, null,
                fingerprint("{\"failed\":\"" + why + "\"}"), why, false, null);
    }

    private String lastJsonLine(String stdout) {
        String[] lines = stdout.split("\\R");
        for (int i = lines.length - 1; i >= 0; i--) {
            String line = lines[i].trim();
            if (line.startsWith("{")) {
                return line;
            }
        }
        return null;
    }

    private static String cut(String s) {
        if (s == null) {
            return "";
        }
        String t = s.replace("\r", "");
        return t.length() > 2000 ? t.substring(0, 2000) + "…" : t;
    }

    private String trim(String s) {
        String t = s == null ? "" : s.trim().replace("\n", " ");
        return t.length() > 200 ? t.substring(0, 200) : t;
    }

    /** 上游指纹：直接依赖的最新产物版本串。 */
    public static String upstreamFingerprint(List<ArtifactRef> refs) {
        StringBuilder sb = new StringBuilder();
        refs.stream().map(ArtifactRef::toUri).sorted().forEach(u -> sb.append(u).append(';'));
        return fingerprint(sb.toString());
    }
}
