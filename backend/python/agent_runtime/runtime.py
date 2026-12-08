"""agent-runtime 入口。

用法（与控制面约定）：
    python runtime.py            < task.json      # stdin 收任务信封，stdout 最后一行打印结果信封
    python runtime.py --selftest                 # 本地自检：跑一遍分镜环节，打印终态
    python runtime.py --check-prompts            # 离线核对 15 份提示词与输出契约（不联网、不花钱）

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

from agents.contracts import CONTRACTS  # noqa: E402
from agents.writers import canonical_fp  # noqa: E402
from assembler.assembler import Assembler  # noqa: E402
from envelope.models import ResultEnvelope, TaskEnvelope  # noqa: E402
from graph.subgraph import run_task, to_result_envelope  # noqa: E402
from judges.rules import all_rule_ids  # noqa: E402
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


def check_prompts() -> int:
    """离线核对：15 份提示词是否齐全、front-matter 是否自洽、契约是否真封闭。

    这一步不调模型，所以能在 CI 和每次改提示词后跑。它抓的是
    「配置写错了但代码没报错」这类问题——提示词少一个字段、
    step 名和文件名打架、契约忘了注册，都是上线时才炸的坑。
    """
    from agents.stage_agent import PromptLibrary

    problems: list[str] = []
    lib = PromptLibrary()
    steps = lib.steps()

    if len(steps) != len(CONTRACTS):
        problems.append(f"提示词 {len(steps)} 份，契约 {len(CONTRACTS)} 个，数量不等")

    for step in CONTRACTS:
        if step not in steps:
            problems.append(f"{step}：缺提示词文件")

    for step in steps:
        try:
            spec = lib.load(step)
        except Exception as e:  # 装载失败就是配置错了，记下来继续查下一份
            problems.append(f"{step}：装载失败 {type(e).__name__}: {e}")
            continue
        if not spec.body.strip():
            problems.append(f"{step}：正文为空")
        if spec.version < 1:
            problems.append(f"{step}：version 非法")
        if step not in CONTRACTS:
            problems.append(f"{step}：有提示词但没注册输出契约")
        for dep in spec.depends:
            if dep not in CONTRACTS:
                problems.append(f"{step}：depends 指向未知环节 {dep}")
        for need in spec.inputs:
            if "{" + need + "}" not in spec.body:
                problems.append(f"{step}：inputs 声明了 {need} 但正文没用到")
        # 契约必须真能生成 schema，且必须 forbid extra
        model = CONTRACTS.get(step)
        if model is not None:
            try:
                schema = model.model_json_schema()
            except Exception as e:
                problems.append(f"{step}：契约无法生成 schema {e}")
                continue
            if schema.get("additionalProperties") is not False:
                problems.append(f"{step}：契约没开 extra=forbid，模型能塞额外字段")

    report = {
        "prompts": len(steps),
        "contracts": len(CONTRACTS),
        "rules": len(all_rule_ids()),
        "ruleIds": all_rule_ids(),
        "problems": problems,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not problems else 1


def main(argv: list[str]) -> int:
    if "--dump-rules" in argv:
        # 判据元数据的真源是 judges/rules.py，这里只做导出。
        # 控制面读这份 JSON 写 judge_rule 表，管理端「质量规矩」页读库。
        from judges.rules import dump_rule_meta
        print(json.dumps(dump_rule_meta(), ensure_ascii=False, indent=2))
        return 0

    if "--check-prompts" in argv:
        return check_prompts()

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
