package com.comic.controlplane.repo;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Optional;

/** 项目库读写。项目本身只存选题与配置，进度和花费从它最新的那次运行里取。 */
@Repository
public class ProjectRepository {

    private final JdbcTemplate jdbc;

    public ProjectRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public record ProjectRow(long id, String name, String topic, String genre, String artStyle,
                             int episodeCount, int budgetPerEpisode, String coverRef, String status,
                             String updated, String runNo, String stage, String runStatus,
                             int spentCredit, int budgetCredit, int stepsDone, int stepsTotal) {
    }

    private static final String SELECT_BASE = """
            SELECT p.id, p.project_name, p.topic, COALESCE(p.genre,'') AS genre, p.art_style,
                   p.episode_count, p.budget_per_episode, COALESCE(p.cover_ref,'') AS cover_ref, p.status,
                   substr(p.update_time, 6, 5) AS updated,
                   COALESCE(r.run_no,'') AS run_no, COALESCE(r.stage,'') AS stage,
                   COALESCE(r.status,'') AS run_status,
                   COALESCE(r.spent_credit,0) AS spent, COALESCE(b.limit_credit,r.budget_credit,0) AS cap,
                   COALESCE((SELECT COUNT(*) FROM wf_step s WHERE s.run_id = r.id),0) AS steps_total,
                   COALESCE((SELECT COUNT(*) FROM wf_step s WHERE s.run_id = r.id AND s.state='SUCCEEDED'),0) AS steps_done
            FROM projects p
            LEFT JOIN wf_run r ON r.id = (SELECT MAX(id) FROM wf_run WHERE project_id = p.id)
            LEFT JOIN budget_token b ON b.run_id = r.id AND b.is_deleted = 0
            WHERE p.is_deleted = 0
            """;

    private static final RowMapper<ProjectRow> MAPPER = (rs, i) -> new ProjectRow(
            rs.getLong("id"), rs.getString("project_name"), rs.getString("topic"),
            rs.getString("genre"), rs.getString("art_style"),
            rs.getInt("episode_count"), rs.getInt("budget_per_episode"),
            rs.getString("cover_ref"), rs.getString("status"), rs.getString("updated"),
            rs.getString("run_no"), rs.getString("stage"), rs.getString("run_status"),
            rs.getInt("spent"), rs.getInt("cap"), rs.getInt("steps_done"), rs.getInt("steps_total"));

    public List<ProjectRow> list() {
        return jdbc.query(SELECT_BASE + " ORDER BY p.update_time DESC, p.id DESC", MAPPER);
    }

    public Optional<ProjectRow> find(long id) {
        return jdbc.query(SELECT_BASE + " AND p.id = ?", MAPPER, id).stream().findFirst();
    }

    public long insert(String name, String topic, String genre, String artStyle,
                       int episodeCount, int budgetPerEpisode) {
        jdbc.update("INSERT INTO projects(project_name, topic, genre, art_style, episode_count, budget_per_episode) "
                        + "VALUES(?,?,?,?,?,?)",
                name, topic, genre, artStyle, episodeCount, budgetPerEpisode);
        Long id = jdbc.queryForObject("SELECT last_insert_rowid()", Long.class);
        return id == null ? 0 : id;
    }

    public void touch(long id) {
        jdbc.update("UPDATE projects SET update_time = CURRENT_TIMESTAMP WHERE id = ?", id);
    }
}
