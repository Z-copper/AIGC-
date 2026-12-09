# -*- coding: utf-8 -*-
"""评测用例同步：eval_runner/cases.json（真源）→ eval_suite / eval_case。

用法：
    python scripts/sync_eval_cases.py

254 条用例按来源分两类：
  rule 类（158 条）：某个判据的负例/正例，一个环节一套；
  task 类（96 条）：任务矩阵（预算、修订轮次、降级），一个阶段一套。

DEV / HOLDOUT 按 case_code 的哈希稳定分层（约 20% 进 HOLDOUT）。
**不要用 random**：换一次机器、重跑一次就换一批样本，通过率就没法跨版本比了。

幂等：按 (suite_code, version) 与 (suite_id, case_code) upsert，重复执行只更新不重复插。
"""
from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "backend" / "python" / "eval_runner" / "cases.json"
DB = ROOT / "db" / "app.db"

# 套件归类与分层只在 eval_runner/layers.py 定义一次：落库和跑评测必须同一套口径
sys.path.insert(0, str(ROOT / "backend" / "python"))
from eval_runner.layers import split_of, suite_of  # noqa: E402


def input_of(case: dict) -> dict:
    if case.get("kind") == "rule":
        return {"payload": case.get("payload") or {}}
    return {
        "taskType": case.get("taskType"),
        "revisionNo": case.get("revisionNo", 0),
        "budgetCredit": case.get("budgetCredit"),
    }


def expect_of(case: dict) -> dict:
    if case.get("kind") == "rule":
        return {"ruleId": case.get("ruleId"), "expectPass": case.get("expectPass")}
    return {
        "expectStatus": case.get("expectStatus"),
        "expectNeedsHuman": case.get("expectNeedsHuman"),
    }


def polarity_of(case: dict) -> str:
    if case.get("kind") == "rule":
        return "POS" if case.get("expectPass") else "NEG"
    return "POS"


def sync() -> None:
    data = json.loads(CASES.read_text(encoding="utf-8"))
    cases = data["cases"]

    grouped: dict[str, list[dict]] = defaultdict(list)
    for c in cases:
        grouped[suite_of(c)[0]].append(c)

    conn = sqlite3.connect(DB, timeout=10)
    try:
        cur = conn.cursor()
        suite_rows = case_rows = 0
        for suite_code, members in grouped.items():
            agent = suite_of(members[0])[1]
            taxonomy = {
                "polarity": dict(Counter(polarity_of(c) for c in members)),
                "split": dict(Counter(split_of(c["id"]) for c in members)),
                "ruleIds": sorted({c["ruleId"] for c in members if c.get("ruleId")}),
                "taskTypes": sorted({c["taskType"] for c in members if c.get("taskType")}),
            }

            cur.execute("SELECT id FROM eval_suite WHERE suite_code=? AND version=1", (suite_code,))
            row = cur.fetchone()
            if row:
                suite_id = row[0]
                cur.execute(
                    "UPDATE eval_suite SET agent_name=?, case_count=?, error_taxonomy=?,"
                    " update_time=CURRENT_TIMESTAMP WHERE id=?",
                    (agent, len(members), json.dumps(taxonomy, ensure_ascii=False), suite_id),
                )
            else:
                cur.execute(
                    "INSERT INTO eval_suite(suite_code, agent_name, version, case_count, error_taxonomy)"
                    " VALUES(?,?,1,?,?)",
                    (suite_code, agent, len(members), json.dumps(taxonomy, ensure_ascii=False)),
                )
                suite_id = cur.lastrowid
                suite_rows += 1

            for c in members:
                cur.execute(
                    "INSERT INTO eval_case(suite_id, case_code, polarity, split, input_json, expect_json)"
                    " VALUES(?,?,?,?,?,?)"
                    " ON CONFLICT(suite_id, case_code) DO UPDATE SET"
                    "  polarity=excluded.polarity, split=excluded.split,"
                    "  input_json=excluded.input_json, expect_json=excluded.expect_json,"
                    "  update_time=CURRENT_TIMESTAMP",
                    (
                        suite_id,
                        c["id"],
                        polarity_of(c),
                        split_of(c["id"]),
                        json.dumps(input_of(c), ensure_ascii=False),
                        json.dumps(expect_of(c), ensure_ascii=False),
                    ),
                )
                case_rows += 1

        conn.commit()

        total_case = cur.execute("SELECT COUNT(*) FROM eval_case").fetchone()[0]
        total_suite = cur.execute("SELECT COUNT(*) FROM eval_suite").fetchone()[0]
        split = dict(cur.execute("SELECT split, COUNT(*) FROM eval_case GROUP BY split").fetchall())
        pol = dict(cur.execute("SELECT polarity, COUNT(*) FROM eval_case GROUP BY polarity").fetchall())
    finally:
        conn.close()

    print(f"套件 {total_suite} 个（新建 {suite_rows}），用例 {total_case} 条（写入 {case_rows}）")
    print(f"分层 {split} / 极性 {pol}")


if __name__ == "__main__":
    sync()
