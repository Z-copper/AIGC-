"""eval-runner 骨架：把「评测用例 → 跑环节 → 记结果 → 回归门」串起来。

第一期只做机判通道，用例来自 cases.json（真实评测集在库里 eval_case 表，第二期接）。
判分口径：期望状态一致即通过；期望 needsHuman 也一并校验。
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

PY_ROOT = Path(__file__).resolve().parents[1]        # backend/python
sys.path.insert(0, str(PY_ROOT / "agent_runtime"))

from agents.writers import canonical_fp  # noqa: E402,F401  供用例自定义判分时复用
from assembler.assembler import Assembler  # noqa: E402
from graph.subgraph import run_task, to_result_envelope  # noqa: E402
from judges.rules import run_all  # noqa: E402
from providers.llm import LlmProvider  # noqa: E402

CASES = Path(__file__).resolve().parent / "cases.json"


@dataclass
class CaseOutcome:
    case_id: str
    passed: bool
    expected: str
    actual: str
    detail: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"caseId": self.case_id, "passed": self.passed,
                "expected": self.expected, "actual": self.actual, "detail": self.detail}


def load_cases(path: Path = CASES) -> List[Dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["cases"] if isinstance(data, dict) else data


def _safe_name(case_id: str) -> str:
    """case id 里的冒号在 Windows 上不能当目录名（runNo 会成为 artifacts 子目录）。"""
    return case_id.replace(":", "-")


def _run_task_case(case: Dict[str, Any], assembler: Assembler, llm: LlmProvider, out_dir: Path) -> CaseOutcome:
    safe = _safe_name(case["id"])
    task = {
        "taskId": f"eval-{safe}",
        "idempotencyKey": case["id"],
        "taskType": case["taskType"],
        "runNo": f"EVAL-{safe}",
        "revisionNo": int(case.get("revisionNo", 0)),
        "upstreamRefs": [],
        "budgetCredit": int(case.get("budgetCredit", 120)),
        "humanComment": case.get("humanComment", ""),
    }
    final = run_task(task, assembler, llm, out_dir)
    result = to_result_envelope(task, final)
    expected = case["expectStatus"]
    ok = result["status"] == expected
    if "expectNeedsHuman" in case:
        ok = ok and bool(result["needsHuman"]) == bool(case["expectNeedsHuman"])
    return CaseOutcome(case_id=case["id"], passed=ok, expected=expected,
                       actual=result["status"], detail=result.get("judgeSummary", ""))


def _run_rule_case(case: Dict[str, Any]) -> CaseOutcome:
    """判据级用例：给一个变异 payload，断言指定判据的判定与期望一致。

    这是评测集的主体（P2-6）：每条判据至少一个反例。判据改坏了
    「该拦的没拦」在这里当场暴露，不用等真金白银跑完链路才发现。
    """
    step_key = case["stepKey"]
    stage = step_key.split(".")[0]
    rule_id = case["ruleId"]
    results = run_all(stage, case["payload"], step_key)
    hit = next((r for r in results if r.rule_id == rule_id), None)
    if hit is None:
        return CaseOutcome(case["id"], False, f"rule {rule_id} 存在", "not-registered",
                           "判据没有挂到这个环节——注册表漏了")
    expect_pass = bool(case["expectPass"])
    detail = hit.message or ("通过" if hit.passed else "未通过")
    ok = hit.passed == expect_pass
    # BLOCK/WARN 口径一致：期望打回的用例若只出 WARN 也算不达标
    if ok and not expect_pass and case.get("expectSeverity"):
        ok = hit.severity == case["expectSeverity"]
    return CaseOutcome(case["id"], ok,
                       f"{'通过' if expect_pass else '不通过'}",
                       "通过" if hit.passed else f"不通过({hit.severity})", detail)


def run_suite(cases: List[Dict[str, Any]] | None = None, out_dir: Path | None = None) -> Dict[str, Any]:
    cases = cases if cases is not None else load_cases()
    out_dir = out_dir or Path(__file__).resolve().parents[3] / ".artifacts" / "eval"
    assembler, llm = Assembler(), LlmProvider()
    outcomes = []
    for c in cases:
        if c.get("kind") == "rule":
            outcomes.append(_run_rule_case(c))
        else:
            outcomes.append(_run_task_case(c, assembler, llm, out_dir))
    passed = sum(1 for o in outcomes if o.passed)
    return {
        "total": len(outcomes),
        "passed": passed,
        "failed": len(outcomes) - passed,
        "gate": "PASS" if passed == len(outcomes) else "BLOCK",   # 回归门：全绿才放行
        "cases": [o.as_dict() for o in outcomes],
    }


if __name__ == "__main__":
    report = run_suite()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["gate"] == "PASS" else 1)
