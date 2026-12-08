"""agent-runtime 入口。

用法（与控制面约定）：
    python runtime.py            < task.json      # stdin 收任务信封，stdout 最后一行打印结果信封
    python runtime.py --selftest                 # 本地自检：跑一遍分镜环节，打印终态

约束：
  - 只认信封里给的引用，不读库、不抢 SQLite 写锁；
  - 产物写文件（.artifacts/），库里只存 ref；
  - 退出码 0 = 跑完（成败都算跑完），非 0 = 运行时异常。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agents.writers import canonical_fp  # noqa: E402
from assembler.assembler import Assembler  # noqa: E402
from envelope.models import ResultEnvelope, TaskEnvelope  # noqa: E402
from graph.subgraph import run_task, to_result_envelope  # noqa: E402
from providers.llm import LlmProvider  # noqa: E402


def artifacts_dir() -> Path:
    env = os.environ.get("ARTIFACTS_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[3] / ".artifacts"


def execute(task_dict: dict) -> dict:
    task = TaskEnvelope.model_validate(task_dict)          # 信封双向校验：不合格直接抛
    llm = LlmProvider()
    assembler = Assembler()

    final = run_task(task.model_dump(), assembler, llm, artifacts_dir())
    raw = to_result_envelope(task.model_dump(), final)
    # 把本次任务消耗的 token 带回去：控制面按它折算积分、写事件，账单才查得到
    usage = llm.stats.as_dict()
    if usage:
        raw["usage"] = usage
    result = ResultEnvelope.model_validate(raw)           # 出门前再校验一次
    return result.model_dump()


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        demo = {
            "taskId": "T-SELFTEST-001",
            "idempotencyKey": "selftest",
            "taskType": "board.storyboard",
            "runNo": "R-SELFTEST",
            "revisionNo": 0,
            "upstreamRefs": [],
            "budgetCredit": 120,
            "humanComment": "",
        }
        print(json.dumps(execute(demo), ensure_ascii=False, indent=2))
        return 0

    raw = sys.stdin.read().strip()
    if not raw:
        print("empty task envelope", file=sys.stderr)
        return 2
    try:
        task_dict = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"非法 JSON: {e}", file=sys.stderr)
        return 2

    try:
        result = execute(task_dict)
    except Exception as e:  # 信封不合格或运行炸了，都回 failed，不让控制面等超时
        result = {
            "taskId": task_dict.get("taskId", ""),
            "status": "failed",
            "artifactRef": None,
            "payloadFp": canonical_fp({"failed": str(e)}),
            "judgeSummary": f"运行时异常：{type(e).__name__}: {e}",
            "needsHuman": False,
        }

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
