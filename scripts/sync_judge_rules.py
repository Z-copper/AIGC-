# -*- coding: utf-8 -*-
"""判据元数据同步：judges/rules.py（真源）→ db/app.db 的 judge_rule 表。

用法：
    python scripts/sync_judge_rules.py

机制：调 runtime.py --dump-rules 拿全量判据 JSON（138 条），
按 rule_code 幂等 upsert 进库。已存在的只更新内容，不重复插入。
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = ROOT / ".venv" / "Scripts" / "python.exe"
DB = ROOT / "db" / "app.db"


def dump_rules() -> list[dict]:
    r = subprocess.run(
        [str(PY), "-m", "agent_runtime.runtime", "--dump-rules"],
        cwd=ROOT / "backend" / "python",
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if r.returncode != 0:
        raise SystemExit(f"dump-rules 失败：{r.stderr}")
    return json.loads(r.stdout)


def sync(rules: list[dict]) -> None:
    conn = sqlite3.connect(DB, timeout=10)
    try:
        cur = conn.cursor()
        inserted = updated = 0
        for m in rules:
            cur.execute(
                "SELECT id FROM judge_rule WHERE rule_code = ?",
                (m["ruleCode"],),
            )
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    "INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (m["ruleCode"], m["scope"], m["severity"], m["incidentRef"], m["fixHint"]),
                )
                inserted += 1
            else:
                cur.execute(
                    "UPDATE judge_rule SET scope=?, severity=?, incident_ref=?, fix_hint=?,"
                    " update_time=CURRENT_TIMESTAMP WHERE id=?",
                    (m["scope"], m["severity"], m["incidentRef"], m["fixHint"], row[0]),
                )
                updated += 1
        conn.commit()
        total = cur.execute(
            "SELECT COUNT(*) FROM judge_rule WHERE is_deleted = 0"
        ).fetchone()[0]
        print(f"新增 {inserted} · 更新 {updated} · 表内共 {total} 条（目标 138）")
        if total < 138:
            raise SystemExit(f"落库数 {total} 少于 138，检查 dump 输出")
    finally:
        conn.close()


if __name__ == "__main__":
    sync(dump_rules())
