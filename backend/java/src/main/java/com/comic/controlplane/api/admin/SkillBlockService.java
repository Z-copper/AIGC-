package com.comic.controlplane.api.admin;

import org.springframework.stereotype.Service;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 行业知识库：直接扫 skills/L1/*.md。
 *
 * **不读 skill_block 表。** 文件才是真源——装配器（Python 侧 Assembler）实际加载的就是这些 md，
 * 如果页面读表，表和文件一旦不同步，页面展示的就不是模型真正拿到的东西。
 * 宁可少一层缓存，也不要「页面说有 28 块、模型只拿到 3 块」这种事。
 *
 * 表留着以后做「块的历史版本」时再用。
 */
@Service
public class SkillBlockService {

    /** 一块规则的展示形态。字段与 md 的 front-matter 一一对应。 */
    public record SkillBlockView(String blockCode, String name, String domain, int priority,
                                 List<String> taskTypes, String source, String license,
                                 String appliesTo, String invalidWhen, int charLen) {
    }

    public List<SkillBlockView> blocks() {
        Path dir = findSkillsDir();
        if (dir == null || !Files.isDirectory(dir)) {
            return List.of();
        }
        List<SkillBlockView> out = new ArrayList<>();
        try (var stream = Files.list(dir)) {
            stream.filter(p -> p.getFileName().toString().endsWith(".md"))
                    .sorted()
                    .forEach(p -> out.add(parse(p)));
        } catch (IOException e) {
            return out;
        }
        return out;
    }

    /**
     * 找 skills/L1：先看 SKILLS_DIR，再从工作目录和当前 jar 位置向上找。
     * 与 Python 侧 `_find_skills_dir` 用同一套规则，避免两边找到不同目录。
     */
    private Path findSkillsDir() {
        String env = System.getenv("SKILLS_DIR");
        if (env != null && !env.isBlank()) {
            return Paths.get(env);
        }
        for (Path base : Arrays.asList(Paths.get("").toAbsolutePath(), jarDir())) {
            Path cur = base;
            for (int i = 0; i < 4 && cur != null; i++) {
                Path candidate = cur.resolve("skills").resolve("L1");
                if (Files.isDirectory(candidate)) {
                    return candidate;
                }
                cur = cur.getParent();
            }
        }
        return null;
    }

    private Path jarDir() {
        try {
            Path self = Paths.get(SkillBlockService.class.getProtectionDomain()
                    .getCodeSource().getLocation().toURI());
            return Files.isDirectory(self) ? self : self.getParent();
        } catch (Exception e) {
            return Paths.get("").toAbsolutePath();
        }
    }

    private SkillBlockView parse(Path file) {
        String raw;
        try {
            raw = Files.readString(file, StandardCharsets.UTF_8);
        } catch (IOException e) {
            raw = "";
        }
        Map<String, String> meta = new HashMap<>();
        String body = raw;
        if (raw.startsWith("---")) {
            int end = raw.indexOf("\n---", 3);
            if (end > 0) {
                for (String line : raw.substring(3, end).split("\n")) {
                    String t = line.trim();
                    int colon = t.indexOf(':');
                    if (t.isEmpty() || t.startsWith("#") || colon < 0) {
                        continue;
                    }
                    meta.put(t.substring(0, colon).trim(), t.substring(colon + 1).trim());
                }
                body = raw.substring(end + 4);
            }
        }
        String stem = file.getFileName().toString().replace(".md", "");
        return new SkillBlockView(
                stem,
                meta.getOrDefault("name", stem),
                meta.getOrDefault("domain", "未分类"),
                parseInt(meta.get("priority"), 100),
                parseList(meta.get("task_types")),
                meta.getOrDefault("source", "未标注"),
                meta.getOrDefault("license", "未标注"),
                meta.getOrDefault("applies_to", "未标注"),
                meta.getOrDefault("invalid_when", ""),
                body.strip().length()
        );
    }

    private static int parseInt(String v, int fallback) {
        try {
            return v == null ? fallback : Integer.parseInt(v.trim());
        } catch (NumberFormatException e) {
            return fallback;
        }
    }

    private static List<String> parseList(String v) {
        if (v == null || v.isBlank()) {
            return List.of();
        }
        String s = v.trim();
        if (s.startsWith("[") && s.endsWith("]")) {
            s = s.substring(1, s.length() - 1);
        }
        List<String> out = new ArrayList<>();
        for (String part : s.split(",")) {
            String p = part.trim().replaceAll("^['\"]|['\"]$", "");
            if (!p.isEmpty()) {
                out.add(p);
            }
        }
        return out;
    }
}
