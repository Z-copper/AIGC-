"""用例的套件归类与 DEV/HOLDOUT 分层。

同步脚本（落库）和 runner（跑评测）必须用同一套规则，否则落库分到 HOLDOUT
的用例，跑的时候被当成 DEV 放出来调参，分层就形同虚设。
所以这两件事只在这里定义一次。
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, Tuple


def split_of(case_code: str) -> str:
    """稳定分层：同一个 case_code 永远落在同一层。

    不用 random —— 换机器、重跑一次就换一批样本，通过率没法跨版本比。
    """
    h = int(hashlib.sha1(case_code.encode("utf-8")).hexdigest()[:8], 16)
    return "HOLDOUT" if h % 5 == 0 else "DEV"


def suite_of(case: Dict[str, Any]) -> Tuple[str, str]:
    """(suite_code, agent_name)。

    rule 类按环节建套件（rules.<stepKey>）；
    任务矩阵按阶段建套件（task.<stage>）—— 它测的是链路能不能跑通，不是某条判据。
    """
    if case.get("kind") == "rule":
        step = case.get("stepKey") or "unknown"
        return f"rules.{step}", step
    task_type = str(case.get("taskType") or "unknown")
    stage = task_type.split(".")[0]
    return f"task.{stage}", stage
