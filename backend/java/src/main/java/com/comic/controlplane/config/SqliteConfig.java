package com.comic.controlplane.config;

import org.springframework.boot.ApplicationRunner;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.jdbc.core.JdbcTemplate;

import javax.sql.DataSource;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;

/**
 * SQLite(WAL) 配置。
 * 单写者：只有 control-plane 写状态库；Python 侧只写产物文件，不抢写锁。
 * 启动时自动执行 db/schema.sql（带 IF NOT EXISTS，可重复执行）。
 *
 * 注意：不能用 Spring 的 ScriptUtils —— 它按分号直接切语句，会把触发器
 * （BEGIN ... END）从中间切断。这里按行累积，触发器整体算一条语句。
 */
@Configuration
public class SqliteConfig {

    private static final String[] SCHEMA_CANDIDATES = {
            "db/schema.sql", "../db/schema.sql", "../../db/schema.sql"
    };

    /** 项目根在变（backend/java 下跑、根目录下跑），所以按候选路径依次找，不写死一层。 */
    static Path resolveSchemaPath() {
        String env = System.getenv("SCHEMA_PATH");
        if (env != null && !env.isBlank()) {
            return Path.of(env);
        }
        for (String candidate : SCHEMA_CANDIDATES) {
            Path p = Path.of(candidate);
            if (Files.exists(p)) {
                return p.toAbsolutePath().normalize();
            }
        }
        return Path.of(SCHEMA_CANDIDATES[SCHEMA_CANDIDATES.length - 1]).toAbsolutePath().normalize();
    }

    @Bean
    public JdbcTemplate jdbcTemplate(DataSource dataSource) {
        JdbcTemplate tpl = new JdbcTemplate(dataSource);
        tpl.setQueryTimeout(30);
        return tpl;
    }

    @Bean
    public ApplicationRunner databaseInitializer(DataSource dataSource) {
        return args -> {
            Path schemaPath = resolveSchemaPath();
            if (!Files.exists(schemaPath)) {
                System.err.println("[control-plane] schema.sql 未找到: " + schemaPath + "，跳过自动建表。");
                return;
            }
            List<String> statements = split(Files.readString(schemaPath, StandardCharsets.UTF_8));
            int ok = 0;
            try (Connection conn = dataSource.getConnection(); Statement st = conn.createStatement()) {
                st.execute("PRAGMA busy_timeout=5000");
                for (String sql : statements) {
                    st.execute(sql);
                    ok++;
                }
                // 轻量迁移：schema 用的是 CREATE IF NOT EXISTS，不会给已存在的表补列。
                // 第二期给预算表加了 llm_tokens，老库在这里补上。
                ensureColumn(st, "budget_token", "llm_tokens", "INTEGER NOT NULL DEFAULT 0");
            }
            System.out.println("[control-plane] 数据库初始化完成，执行 " + ok + " 条语句 (schema: " + schemaPath + ")");
        };
    }

    /** 列不存在才补，重复执行无害。只用于加列，不用于改类型或删列。 */
    private static void ensureColumn(Statement st, String table, String column, String ddl) throws SQLException {
        boolean exists = false;
        try (ResultSet rs = st.executeQuery("PRAGMA table_info(" + table + ")")) {
            while (rs.next()) {
                if (column.equalsIgnoreCase(rs.getString("name"))) {
                    exists = true;
                    break;
                }
            }
        }
        if (!exists) {
            st.execute("ALTER TABLE " + table + " ADD COLUMN " + column + " " + ddl);
            System.out.println("[control-plane] 迁移：" + table + "." + column + " 已补上");
        }
    }

    /**
     * 按行切分 SQL 语句：普通语句以分号结束；触发器从 CREATE TRIGGER 开始，
     * 到单独的 END; 才结束。行内 -- 注释会被去掉。
     */
    static List<String> split(String script) {
        List<String> out = new ArrayList<>();
        StringBuilder buf = new StringBuilder();
        boolean inTrigger = false;

        for (String raw : script.split("\\R")) {
            String line = stripComment(raw).trim();
            if (line.isEmpty()) {
                continue;
            }
            buf.append(line).append('\n');
            String current = buf.toString().trim();

            if (!inTrigger && current.regionMatches(true, 0, "CREATE TRIGGER", 0, "CREATE TRIGGER".length())) {
                inTrigger = true;
            }
            if (inTrigger) {
                if (line.equalsIgnoreCase("END;")) {
                    out.add(current);
                    buf.setLength(0);
                    inTrigger = false;
                }
            } else if (line.endsWith(";")) {
                out.add(current);
                buf.setLength(0);
            }
        }
        if (!buf.toString().trim().isEmpty()) {
            out.add(buf.toString().trim());
        }
        return out;
    }

    private static String stripComment(String line) {
        int idx = line.indexOf("--");
        return idx >= 0 ? line.substring(0, idx) : line;
    }
}
