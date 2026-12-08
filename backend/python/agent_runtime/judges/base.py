"""判据公共层：JudgeResult 与小工具。rules.py / rules_ext.py 共用，避免循环导入。"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import List, Tuple


@dataclass
class JudgeResult:
    """severity 决定打回行为：BLOCK 未过 → 修订回环；WARN 未过 → 只记录不打回。

    这是「宁可漏判不可错杀」的落地：结构错误（锚点、编号、外键）是 BLOCK，
    风格与规模建议（钩子条数、近焦占比）是 WARN。WARN 打回会让修订回环
    变成抽卡——样例实测 12 环节被规模判据误杀，全是 WARN 类。
    """

    rule_id: str
    passed: bool
    message: str = ""
    severity: str = "BLOCK"

    def as_dict(self) -> dict:
        return {"ruleId": self.rule_id, "passed": self.passed,
                "message": self.message, "severity": self.severity}


def _r(rid: str, ok: bool, msg: str = "", sev: str = "WARN") -> JudgeResult:
    return JudgeResult(rid, bool(ok), "" if ok else msg, sev)


def _lst(payload: dict, key: str) -> List[dict]:
    v = payload.get(key)
    return v if isinstance(v, list) else []


def _s(v: object) -> str:
    return str(v or "").strip()


def _num(v: object):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _dup_bad(pairs: List[Tuple[str, str]], rid: str, what: str, sev: str = "WARN") -> JudgeResult:
    seen, dups = set(), []
    for label, val in pairs:
        if val in seen and val not in dups:
            dups.append(f"{label}({val})")
        seen.add(val)
    return _r(rid, not dups, f"{what}重复：" + "、".join(dups[:6]), sev)


def _payload_text(payload: dict) -> str:
    try:
        return json.dumps(payload, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return str(payload)


_AGE_RE = re.compile(r"\d{1,2}\s*[-~到]\s*\d{1,2}")
_ANCHOR_RE = re.compile(r"^@[A-Z]{3}-\d{2}$")
_RANGE_RE = re.compile(r"^\d{1,3}\s*-\s*\d{1,3}$")
_PLACEHOLDER_RE = re.compile(r"待定|TBD|TODO|占位|XXX|placeholder", re.IGNORECASE)
