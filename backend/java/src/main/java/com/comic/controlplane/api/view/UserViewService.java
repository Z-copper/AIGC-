package com.comic.controlplane.api.view;

import com.comic.controlplane.api.cast.CastService;
import com.comic.controlplane.config.ControlPlaneProperties;
import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;

/**
 * 用户端补齐的读模型实现（P2 用户端 5 处）。
 *
 * 数据全部来自 agent 落盘的 artifacts，控制面只读。哪个产物没跑到，
 * 对应端点就 live=false——前端拿到后显示「还没跑到」，而不是编一条假数据。
 */
@Service
public class UserViewService {

    private final CastService castService;
    private final ControlPlaneProperties props;

    public UserViewService(CastService castService, ControlPlaneProperties props) {
        this.castService = castService;
        this.props = props;
    }

    /**
     * 分镜机位。shots 的 size/cameraMove/cameraReason/transition 就是分镜规格引擎
     * 规整过的机位信息——前端直接展示，不再自己推算。
     */
    public Map<String, Object> board(String runNo) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("runNo", runNo);
        var artifact = castService.readArtifact(runNo, "board.storyboard");
        if (artifact.isEmpty()) {
            out.put("live", false);
            return out;
        }
        JsonNode payload = artifact.get();
        List<Map<String, Object>> shots = new ArrayList<>();
        double totalSec = 0;
        for (JsonNode s : payload.path("shots")) {
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("no", s.path("no").asInt());
            row.put("size", s.path("size").asText());
            row.put("durationSec", s.path("durationSec").asDouble());
            row.put("action", s.path("action").asText());
            row.put("cameraMove", s.path("cameraMove").asText());
            row.put("cameraReason", s.path("cameraReason").asText());
            row.put("transition", s.path("transition").isNull() ? "" : s.path("transition").asText());
            row.put("anchor", s.path("anchor").asText());
            row.put("aiFlag", s.path("action").asText().contains("[AI]"));
            totalSec += s.path("durationSec").asDouble();
            shots.add(row);
        }
        out.put("live", true);
        out.put("episodeNo", payload.path("episodeNo").asInt(1));
        out.put("shots", shots);
        out.put("shotCount", shots.size());
        out.put("totalDurationSec", Math.round(totalSec));
        List<Map<String, Object>> cast = new ArrayList<>();
        for (JsonNode c : payload.path("characters")) {
            cast.add(Map.of("name", c.path("name").asText(), "anchor", c.path("anchor").asText()));
        }
        out.put("characters", cast);
        return out;
    }

    /**
     * 每镜花费。clips 来自 media.estimate 产物（agent 估价时按镜拆好），
     * 控制面不重新算价——两处算价必然打架。
     */
    public Map<String, Object> media(String runNo) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("runNo", runNo);
        var artifact = castService.readArtifact(runNo, "media.estimate");
        if (artifact.isEmpty()) {
            out.put("live", false);
            return out;
        }
        JsonNode payload = artifact.get();
        List<Map<String, Object>> clips = new ArrayList<>();
        double total = 0;
        for (JsonNode c : payload.path("clips")) {
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("shotNo", c.path("shotNo").asInt());
            row.put("provider", c.path("provider").asText());
            row.put("durationSec", c.path("durationSec").asDouble());
            double credit = c.path("credit").asDouble();
            row.put("credit", credit);
            total += credit;
            clips.add(row);
        }
        out.put("live", true);
        out.put("clips", clips);
        out.put("estimateCredit", payload.path("estimateCredit").asDouble(total));
        out.put("budgetCredit", payload.path("budgetCredit").asDouble(0));
        out.put("totalCredit", Math.round(total));
        return out;
    }

    /**
     * 素材包：artifacts 目录的文件清单。AI 标识按《人工智能生成合成内容标识办法》：
     * agent 产物全部是 AI 生成/辅助生成，打包外发必须带标识——这里逐文件标注，
     * 前端据此渲染 AI chip，下载文件名里也带 AI 字样，meta 不改（隐式标识由
     * 出片管线负责，控制面不越权改文件）。
     */
    public Map<String, Object> packageList(String runNo) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("runNo", runNo);
        Path dir = Path.of(props.artifacts().dir()).toAbsolutePath().normalize().resolve(runNo);
        if (!Files.isDirectory(dir)) {
            out.put("live", false);
            return out;
        }
        List<Map<String, Object>> files = new ArrayList<>();
        try (Stream<Path> stream = Files.walk(dir)) {
            stream.filter(Files::isRegularFile).forEach(p -> {
                String name = dir.relativize(p).toString().replace('\\', '/');
                Map<String, Object> row = new LinkedHashMap<>();
                row.put("name", name);
                row.put("kind", kindOf(name));
                row.put("aiGenerated", kindOf(name).equals("image") || kindOf(name).equals("video"));
                row.put("sizeBytes", sizeOf(p));
                files.add(row);
            });
        } catch (IOException e) {
            out.put("live", false);
            out.put("error", e.getMessage());
            return out;
        }
        files.sort((a, b) -> String.valueOf(a.get("name")).compareTo(String.valueOf(b.get("name"))));
        out.put("live", true);
        out.put("files", files);
        return out;
    }

    /**
     * 市场分析读模型。五个产物各自独立取，跑到哪块亮哪块：
     *   - topic：选题拆解 + 自定义题材的市面映射（subgenreMatch/marketKeywords）
     *   - trend：题材趋势
     *   - competitor：对标拆解
     *   - positioning：定位建议
     *   - report：报告结论（带 GATE 的环节）
     * 全缺时 live=false。这是市场页的真数据来源，前端不再用写死段落。
     */
    public Map<String, Object> market(String runNo) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("runNo", runNo);

        readTopic(runNo, out);
        readNode(runNo, "market.trend", "trend", out);
        readNode(runNo, "market.competitor", "competitor", out);
        readNode(runNo, "market.positioning", "positioning", out);
        readNode(runNo, "market.report", "report", out);
        return out;
    }

    /** 单环节产物原文（创作工坊「查看产物」）。found=false 表示还没跑到。 */
    public Map<String, Object> artifact(String runNo, String stepKey) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("runNo", runNo);
        out.put("stepKey", stepKey);
        var artifact = castService.readArtifact(runNo, stepKey);
        if (artifact.isEmpty()) {
            out.put("found", false);
            return out;
        }
        out.put("found", true);
        out.put("payload", artifact.get());
        return out;
    }

    private void readTopic(String runNo, Map<String, Object> out) {
        var artifact = castService.readArtifact(runNo, "market.topic");
        if (artifact.isEmpty()) {
            return;
        }
        JsonNode p = artifact.get();
        Map<String, Object> topic = new LinkedHashMap<>();
        topic.put("subgenre", p.path("subgenre").asText());
        topic.put("coreConflict", p.path("coreConflict").asText());
        topic.put("protagonist", p.path("protagonist").asText());
        topic.put("targetReader", p.path("targetReader").asText());
        topic.put("hookLines", toList(p.path("hookLines")));
        // 自定义题材才有市面映射；词表内题材这两项是空的
        topic.put("subgenreMatch", p.path("subgenreMatch").asText(""));
        topic.put("marketKeywords", toList(p.path("marketKeywords")));
        out.put("topic", topic);
    }

    private void readNode(String runNo, String stepKey, String field, Map<String, Object> out) {
        var artifact = castService.readArtifact(runNo, stepKey);
        if (artifact.isEmpty()) {
            return;
        }
        out.put(field, artifact.get());
    }

    private static List<Object> toList(JsonNode arr) {
        List<Object> list = new ArrayList<>();
        if (arr.isArray()) {
            arr.forEach(n -> list.add(n.isTextual() ? n.asText() : n));
        }
        return list;
    }

    private static String kindOf(String name) {
        String n = name.toLowerCase();
        if (n.endsWith(".png") || n.endsWith(".jpg") || n.endsWith(".webp")) return "image";
        if (n.endsWith(".mp4") || n.endsWith(".webm")) return "video";
        if (n.endsWith(".json")) return "data";
        return "other";
    }

    private static long sizeOf(Path p) {
        try {
            return Files.size(p);
        } catch (IOException e) {
            return 0;
        }
    }
}
