"""按 DAG 顺序真跑一条文本链，验证「分环节 Agent」端到端可用。

这是 P2-2 的验收工具，也是以后改提示词后的回归工具：

    LLM_MODE=real .venv/Scripts/python.exe scripts/chain_check.py
    LLM_MODE=real .venv/Scripts/python.exe scripts/chain_check.py --only market
    .venv/Scripts/python.exe scripts/chain_check.py --offline   # 只验装订，不调模型

它比走控制面轻：直接按 workflow.dag 的依赖顺序调 runtime.execute，
同一个 runNo 下落产物，下游就能靠 `depends` 读到上游正文。

输出三样东西，缺一不可：
  1. 每个环节的状态与判据结论；
  2. 是否走了修复轮（repaired）——这是提示词要不要调的信号；
  3. token 总账——二期每一步都要知道钱花在哪。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "python" / "agent_runtime"))

from runtime import execute  # noqa: E402

# 与 workflow.dag 的依赖顺序一致；board.revise 由修订轮触发，不单独跑
CHAIN = [
    "market.topic", "market.trend", "market.competitor",
    "market.audience", "market.positioning", "market.report",
    "story.premise", "story.outline", "story.episodes",
    "story.world", "story.characters", "story.props", "story.script",
    "board.storyboard",
]

BASE_VARS = {
    "topic": "哑巴账房查旧账，牵出自己被卖的身世",
    "genre": "古装权谋",
    "artStyle": "厚涂写实，冷色环境光",
    "episodeCount": "12",
    "episodeNo": "1",
}


def run_chain(steps: list[str], run_no: str, offline: bool) -> dict:
    totals = {"calls": 0, "tokensIn": 0, "tokensOut": 0}
    rows: list[dict] = []
    t0 = time.time()

    for i, step in enumerate(steps, 1):
        task = {
            "taskId": f"T-CHAIN-{i:02d}",
            "idempotencyKey": f"chain-{run_no}-{step}",
            "taskType": step,
            "runNo": run_no,
            "revisionNo": 0,
            "upstreamRefs": [],
            "budgetCredit": 120,
            "humanComment": "",
            "variables": BASE_VARS,
        }
        started = time.time()
        try:
            result = execute(task)
        except Exception as e:  # 单个环节炸了不该拖垮整条链的诊断
            rows.append({"step": step, "status": "EXCEPTION",
                         "detail": f"{type(e).__name__}: {e}", "sec": 0})
            print(f"[{i:02d}/{len(steps)}] {step}  EXCEPTION {e}", flush=True)
            continue

        usage = result.get("usage") or {}
        for k in totals:
            totals[k] += int(usage.get(k, 0))

        # 读产物看引擎与修复情况
        engine, repaired, attempts, degraded = _artifact_meta(run_no, step)
        row = {
            "step": step,
            "status": result.get("status"),
            "judge": result.get("judgeSummary", ""),
            "engine": engine,
            "repaired": repaired,
            "attempts": attempts,
            "degraded": degraded,
            "tokens": int(usage.get("tokensIn", 0)) + int(usage.get("tokensOut", 0)),
            "sec": round(time.time() - started, 1),
        }
        rows.append(row)
        flag = "修复轮" if repaired else ("降级" if degraded else "")
        print(f"[{i:02d}/{len(steps)}] {step:22s} {row['status']:6s} "
              f"{row['engine']:12s} {row['tokens']:5d}tok {row['sec']:5.1f}s {flag}",
              flush=True)

    elapsed = round(time.time() - t0, 1)
    ok = sum(1 for r in rows if r["status"] == "ok")
    return {
        "runNo": run_no,
        "steps": len(steps),
        "ok": ok,
        "failed": len(rows) - ok,
        "repaired": sum(1 for r in rows if r.get("repaired")),
        "degraded": sum(1 for r in rows if r.get("degraded")),
        "tokens": totals,
        "elapsedSec": elapsed,
        "rows": rows,
    }


def _artifact_meta(run_no: str, step: str) -> tuple[str, bool, int, dict]:
    """从落盘产物里读引擎信息。读不到就说明产物没写，也是问题。"""
    art_dir = Path(os.environ.get("ARTIFACTS_DIR") or (ROOT / ".artifacts")) / run_no
    if not art_dir.is_dir():
        return "none", False, 0, {}
    files = sorted(art_dir.glob(f"{step}.r*.json"))
    if not files:
        return "none", False, 0, {}
    payload = json.loads(files[-1].read_text(encoding="utf-8"))
    meta = payload.get("_meta") or {}
    llm = payload.get("_llm") or {}
    return (meta.get("engine", "?"),
            bool(llm.get("repaired")),
            int(llm.get("attempts", 0)),
            meta.get("degraded") or {})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="只跑某个阶段，如 market / story / board")
    ap.add_argument("--run", default="", help="指定 runNo，便于复跑同一目录")
    ap.add_argument("--offline", action="store_true", help="mock 模式，只验装订不花钱")
    args = ap.parse_args()

    steps = [s for s in CHAIN if not args.only or s.startswith(args.only + ".")]
    if not steps:
        print(f"没有匹配 --only {args.only} 的环节", file=sys.stderr)
        return 2

    if args.offline:
        os.environ["LLM_MODE"] = "mock"
    run_no = args.run or f"CHAIN-{time.strftime('%m%d-%H%M')}"

    mode = "mock" if args.offline else os.environ.get("LLM_MODE", "mock")
    print(f"runNo={run_no}  mode={mode}  环节 {len(steps)} 个\n")
    report = run_chain(steps, run_no, args.offline)

    print("\n" + json.dumps({k: v for k, v in report.items() if k != "rows"},
                            ensure_ascii=False, indent=2))
    # 环节级失败才是非零退出：修复轮和降级都是可接受状态，但要看得见
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
