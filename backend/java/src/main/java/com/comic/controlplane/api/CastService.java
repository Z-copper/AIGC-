package com.comic.controlplane.api;

import com.comic.controlplane.config.ControlPlaneProperties;
import com.comic.controlplane.repo.RunRepository;
import com.comic.controlplane.state.EventType;
import com.comic.controlplane.state.StepState;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Stream;

/**
 * 人物外观审查。
 *
 * 数据来源分两处，各管一头：
 *   - 出了哪些角色、三视图长什么样：读 agent 写在 .artifacts 下的产物文件（控制面只读）；
 *   - 用户审没审过：写库里的 asset_review（只追加，每角色每轮一条）。
 * 结论会影响人工门：board.refimage 这道门要所有角色都「满意」才允许放行。
 */
@Service
public class CastService {

    /** 定妆图环节的步骤键。 */
    public static final String STEP_REFIMAGE = "board.refimage";

    private static final Pattern ARTIFACT_FILE = Pattern.compile("board\\.refimage\\.r(\\d+)\\.json");

    private final RunRepository repo;
    private final ControlPlaneProperties props;
    private final ObjectMapper mapper = new ObjectMapper();

    public CastService(RunRepository repo, ControlPlaneProperties props) {
        this.repo = repo;
        this.props = props;
    }

    public record CastMember(String anchor, String name, String look,
                             Map<String, String> views,
                             String decision, String comment, String reviewedAt) {
    }

    public record CastView(String runNo, String gateState, int revisionNo, int approved, int total,
                           boolean canApprove, List<CastMember> members) {
    }

    // ---------------------------------------------------------------- 查询

    public CastView cast(String runNo) {
        RunRepository.RunRow run = repo.findRun(runNo)
                .orElseThrow(() -> new ApiError(404, "没有这个运行: " + runNo));
        Optional<RunRepository.StepRow> step = repo.findStep(run.id(), STEP_REFIMAGE);

        List<CastMember> members = new ArrayList<>();
        int revision = step.map(RunRepository.StepRow::revisionNo).orElse(0);
        String gateState = step.map(RunRepository.StepRow::state).orElse("PENDING");

        Optional<JsonNode> artifact = readLatestArtifact(runNo);
        Map<String, RunRepository.ReviewRow> reviews = new LinkedHashMap<>();
        repo.reviewsAtRevision(run.id(), revision).forEach(r -> reviews.put(r.anchorCode(), r));

        if (artifact.isPresent()) {
            JsonNode chars = artifact.get().path("characters");
            if (chars.isArray()) {
                for (JsonNode c : chars) {
                    RunRepository.ReviewRow review = reviews.get(c.path("anchor").asText());
                    members.add(new CastMember(
                            c.path("anchor").asText(""),
                            c.path("name").asText(""),
                            c.path("look").asText(""),
                            readViews(c.path("views")),
                            review == null ? "PENDING" : review.decision(),
                            review == null ? "" : review.comment(),
                            review == null ? "" : review.createTime()));
                }
            }
        }
        // 审查结论比产物新时（例如上一轮产物已被覆盖），以库里为准补上角色
        for (RunRepository.ReviewRow review : reviews.values()) {
            boolean exists = members.stream().anyMatch(m -> m.anchor().equals(review.anchorCode()));
            if (!exists) {
                members.add(new CastMember(review.anchorCode(), review.anchorCode(), "",
                        Map.of(), review.decision(), review.comment(), review.createTime()));
            }
        }

        int approved = (int) members.stream().filter(m -> "APPROVE".equals(m.decision())).count();
        // 门只在「已出图且停在待人审」时才有意义
        boolean canApprove = StepState.WAITING_GATE.name().equals(gateState)
                && !members.isEmpty() && approved == members.size();

        return new CastView(runNo, gateState, revision, approved, members.size(), canApprove, members);
    }

    /** 供人工门使用：还没点「满意」的角色锚点。 */
    public List<String> pendingApprovals(String runNo) {
        return cast(runNo).members().stream()
                .filter(m -> !"APPROVE".equals(m.decision()))
                .map(CastMember::anchor)
                .toList();
    }

    // ---------------------------------------------------------------- 审查

    @Transactional
    public CastView review(String runNo, String anchor, String decision, String comment) {
        RunRepository.RunRow run = repo.findRun(runNo)
                .orElseThrow(() -> new ApiError(404, "没有这个运行: " + runNo));
        RunRepository.StepRow step = repo.findStep(run.id(), STEP_REFIMAGE)
                .orElseThrow(() -> new ApiError(409, "还没到定妆图环节，不能审人物外观"));

        if (!StepState.WAITING_GATE.name().equals(step.state()) && !StepState.SUCCEEDED.name().equals(step.state())) {
            throw new ApiError(409, "定妆图还没出（当前 " + step.state() + "），没有可审的内容");
        }

        String normalized = decision == null ? "" : decision.trim().toUpperCase();
        if (!"APPROVE".equals(normalized) && !"REVISE".equals(normalized)) {
            throw new ApiError(400, "decision 只能是 APPROVE 或 REVISE");
        }
        CastView view = cast(runNo);
        boolean known = view.members().stream().anyMatch(m -> m.anchor().equals(anchor));
        if (!known) {
            throw new ApiError(404, "这个运行里没有角色 " + anchor);
        }
        if ("REVISE".equals(normalized) && (comment == null || comment.isBlank())) {
            throw new ApiError(400, "不满意要写清哪里不对，否则 Agent 无从改起");
        }

        repo.insertAssetReview(run.id(), anchor, step.revisionNo(), normalized,
                comment == null ? "" : comment.trim());

        String taskId = "cast-" + anchor;
        String fp = AgentDispatcher.fingerprint(
                runNo + "|" + anchor + "|" + step.revisionNo() + "|" + normalized);
        if (!repo.eventExists(taskId, "ASSET_" + normalized, fp)) {
            repo.appendEvent(run.id(), step.id(),
                    "APPROVE".equals(normalized) ? EventType.ASSET_APPROVE.name() : EventType.ASSET_REVISE.name(),
                    taskId, fp, comment);
        }
        return cast(runNo);
    }

    // ---------------------------------------------------------------- 产物读取

    /** 读该运行最新的定妆图产物（按 reversion 号取最大）。 */
    public Optional<JsonNode> readLatestArtifact(String runNo) {
        Path dir = Path.of(props.artifacts().dir()).toAbsolutePath().normalize().resolve(runNo);
        if (!Files.isDirectory(dir)) {
            return Optional.empty();
        }
        try (Stream<Path> files = Files.list(dir)) {
            Optional<Path> newest = files
                    .filter(Files::isRegularFile)
                    .filter(p -> ARTIFACT_FILE.matcher(p.getFileName().toString()).matches())
                    .max(Comparator.comparingInt(p -> revisionOf(p.getFileName().toString())));
            if (newest.isEmpty()) {
                return Optional.empty();
            }
            return Optional.of(mapper.readTree(Files.readString(newest.get())));
        } catch (Exception e) {
            return Optional.empty();
        }
    }

    private static int revisionOf(String fileName) {
        Matcher m = ARTIFACT_FILE.matcher(fileName);
        return m.matches() ? Integer.parseInt(m.group(1)) : -1;
    }

    private static Map<String, String> readViews(JsonNode node) {
        Map<String, String> views = new LinkedHashMap<>();
        if (node.isObject()) {
            node.fieldNames().forEachRemaining(k -> views.put(k, node.path(k).asText("")));
        }
        return views;
    }
}
