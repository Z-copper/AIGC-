package com.comic.controlplane.api;

import com.comic.controlplane.config.ControlPlaneProperties;
import com.comic.controlplane.envelope.ArtifactRef;
import com.comic.controlplane.envelope.ResultEnvelope;
import com.comic.controlplane.envelope.TaskEnvelope;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import org.springframework.stereotype.Component;

import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.List;
import java.util.concurrent.TimeUnit;

/**
 * 把任务信封交给内容侧。
 * 第一期 mode=mock：不调真模型，直接返回 Mock 结果（不花钱）。
 * mode=subprocess：拉起 agent-runtime 子进程，stdin 写信封、stdout 读结果。
 */
@Component
public class AgentDispatcher {

    private final ControlPlaneProperties props;
    private final ObjectMapper mapper = new ObjectMapper().configure(SerializationFeature.ORDER_MAP_ENTRIES_BY_KEYS, true);

    public AgentDispatcher(ControlPlaneProperties props) {
        this.props = props;
    }

    public ResultEnvelope dispatch(TaskEnvelope task) {
        if (props.agentRuntime().mockMode()) {
            return mock(task);
        }
        return subprocess(task);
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

    private ResultEnvelope subprocess(TaskEnvelope task) {
        try {
            ProcessBuilder pb = new ProcessBuilder(props.agentRuntime().cmd(), props.agentRuntime().script());
            pb.redirectErrorStream(false);
            Process process = pb.start();

            String json = mapper.writeValueAsString(task);
            try (OutputStream in = process.getOutputStream()) {
                in.write(json.getBytes(StandardCharsets.UTF_8));
            }

            String stdout = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
            String stderr = new String(process.getErrorStream().readAllBytes(), StandardCharsets.UTF_8);
            boolean finished = process.waitFor(props.agentRuntime().timeoutMs(), TimeUnit.MILLISECONDS);
            if (!finished) {
                process.destroyForcibly();
                return failed(task, "Agent 超时");
            }
            if (process.exitValue() != 0) {
                return failed(task, "Agent 退出码 " + process.exitValue() + " " + trim(stderr));
            }
            String last = lastJsonLine(stdout);
            if (last == null) {
                return failed(task, "Agent 没有返回结果信封: " + trim(stdout));
            }
            return mapper.readValue(last, ResultEnvelope.class);
        } catch (Exception e) {
            return failed(task, "派发失败: " + e.getMessage());
        }
    }

    private ResultEnvelope failed(TaskEnvelope task, String why) {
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
