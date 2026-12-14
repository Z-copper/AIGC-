package com.comic.controlplane.repo;

import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.SingleConnectionDataSource;

import static org.junit.jupiter.api.Assertions.assertEquals;

class RunRepositoryTest {

    @Test
    void readsCurrentBudgetForExistingRunsAndUpdatesBothTables() {
        SingleConnectionDataSource dataSource = new SingleConnectionDataSource("jdbc:sqlite::memory:", true);
        try {
            JdbcTemplate jdbc = new JdbcTemplate(dataSource);
            jdbc.execute("CREATE TABLE wf_run (id INTEGER PRIMARY KEY, run_no TEXT, project_id INTEGER, "
                    + "stage TEXT, status TEXT, budget_credit INTEGER, spent_credit INTEGER, is_deleted INTEGER)");
            jdbc.execute("CREATE TABLE budget_token (run_id INTEGER, limit_credit INTEGER, "
                    + "version INTEGER, is_deleted INTEGER)");
            jdbc.update("INSERT INTO wf_run VALUES (1, 'R-TEST', 1, 'STORY', 'READY', 600, 0, 0)");
            jdbc.update("INSERT INTO budget_token VALUES (1, 900, 0, 0)");

            RunRepository repo = new RunRepository(jdbc);
            assertEquals(900, repo.findRun("R-TEST").orElseThrow().budgetCredit());
            assertEquals(900, repo.listRuns().get(0).budgetCredit());

            repo.updateBudgetLimit(1, 1200);
            assertEquals(1200, repo.findRun("R-TEST").orElseThrow().budgetCredit());
            assertEquals(1200, jdbc.queryForObject(
                    "SELECT budget_credit FROM wf_run WHERE id=1", Integer.class));
        } finally {
            dataSource.destroy();
        }
    }
}
