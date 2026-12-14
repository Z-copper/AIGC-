package com.comic.controlplane.api.story;

import com.comic.controlplane.api.cast.CastService;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * 故事阶段读模型。
 *
 * 两类数据各有一个真源，这里按角色锚点把它们缝在一起：
 *   - 文字（梗概/分集/角色设定）：agent 落在 .artifacts 下的 story.* 产物；
 *   - 人物形象与审查结论：CastService（board.refimage 产物 + asset_review 表）。
 *
 * 为什么按并集而不是按 story.characters 列表：定妆图环节可能比角色设定跑得晚或早，
 * 只认一边就会「有图没文字」或「有文字没图」。用户要的是在这一页看到人长什么样，
 * 缺一边都得显示出来，缺的那部分留空让页面标出来，而不是悄悄少一个人。
 */
@Service
public class StoryService {

    public static final String STEP_PREMISE = "story.premise";
    public static final String STEP_EPISODES = "story.episodes";
    public static final String STEP_CHARACTERS = "story.characters";

    private final CastService castService;
    private final ObjectMapper mapper = new ObjectMapper();

    public StoryService(CastService castService) {
        this.castService = castService;
    }

    /**
     * @param live 三个文本产物是否至少有一个真的存在。false 时页面必须显示「还没跑到」而不是空表格。
     * @param characters 每个元素是角色本体字段 + views/decision/comment/source。
     *                   source=story 表示文字来自角色设定，=cast 表示只有定妆图没见过文字。
     */
    public record StoryView(String runNo, boolean live,
                            JsonNode premise,
                            List<JsonNode> episodes,
                            List<JsonNode> characters,
                            JsonNode positioning,
                            int approved, int total, boolean castAvailable) {
    }

    public StoryView story(String runNo) {
        // cast() 顺带校验运行存在（不存在抛 404），这里不重复查库
        CastService.CastView cast = castService.cast(runNo);

        Optional<JsonNode> premise = castService.readArtifact(runNo, STEP_PREMISE);
        Optional<JsonNode> episodes = castService.readArtifact(runNo, STEP_EPISODES);
        Optional<JsonNode> characters = castService.readArtifact(runNo, STEP_CHARACTERS);

        List<JsonNode> eps = new ArrayList<>();
        episodes.ifPresent(n -> n.path("episodes").forEach(eps::add));

        // 定位产物带 formatSpec（画幅/单集分钟/镜头数区间）：目标时长=单集分钟×集数，前端拼
        Optional<JsonNode> positioning = castService.readArtifact(runNo, "market.positioning");
        return new StoryView(
                runNo,
                premise.isPresent() || episodes.isPresent() || characters.isPresent(),
                premise.orElse(null),
                eps,
                mergeCharacters(characters, cast.members(), castService.readCastImages(runNo)),
                positioning.orElse(null),
                cast.approved(),
                cast.total(),
                cast.total() > 0);
    }

    /**
     * 文字角色与定妆图角色按 anchor 取并集，两边信息互相补。
     *
     * @param imageFiles cast 目录里真实存在的图片。故事阶段往往还没跑到定妆图环节，
     *                   cast() 的成员是空的，但图可能已经由人工或外部平台放进去了，
     *                   所以这里必须单独按文件补一次，否则「有图却显示未出图」。
     */
    private List<JsonNode> mergeCharacters(Optional<JsonNode> characters,
                                           List<CastService.CastMember> members,
                                           Map<String, Map<String, String>> imageFiles) {
        Map<String, ObjectNode> merged = new LinkedHashMap<>();

        characters.ifPresent(node -> {
            for (JsonNode c : node.path("characters")) {
                ObjectNode out = ((ObjectNode) c).deepCopy();
                out.put("source", "story");
                out.put("decision", "NONE");
                out.put("comment", "");
                Map<String, String> imgs = imageFiles.get(out.path("anchor").asText());
                out.set("views", mapper.valueToTree(imgs == null ? Map.of() : imgs));
                merged.put(out.path("anchor").asText(), out);
            }
        });

        for (CastService.CastMember m : members) {
            ObjectNode out = merged.get(m.anchor());
            if (out == null) {
                out = mapper.createObjectNode();
                out.put("anchor", m.anchor());
                out.put("name", m.name());
                out.put("look", m.look());
                out.put("source", "cast");
                merged.put(m.anchor(), out);
            }
            // 定妆图这侧的 look 是实际拿去出图的那句，比角色设定更贴近画面，缺了才补
            if (out.path("look").asText("").isBlank()) {
                out.put("look", m.look());
            }
            // 产物里的 mock:// 不是图，文件里有真图就用真图盖掉
            Map<String, String> imgs = new LinkedHashMap<>(m.views());
            Map<String, String> fromFile = imageFiles.get(m.anchor());
            if (fromFile != null) {
                imgs.putAll(fromFile);
            }
            out.set("views", mapper.valueToTree(imgs));
            out.put("decision", m.decision());
            out.put("comment", m.comment());
        }

        return new ArrayList<>(merged.values());
    }
}
