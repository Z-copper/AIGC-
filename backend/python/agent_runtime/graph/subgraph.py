"""通用子图：所有环节共用同一张图，靠 task_type 分流。

START → router → writer → judge ─┬─ 全通过 → reviewer ─ 通过 → packer → END
                                 │                    └ 不过 → reviser
                                 └─ 未通过 → 还有修订轮次 → reviser → judge（回环）
                                              └ 轮次用尽 → packer（needsHuman=true）
"""

from __future__ import annotations

from typing import Any, Dict, List, TypedDict

from langgraph.graph import END, START, StateGraph

from agents.writers import MockWriter, canonical_fp
from assembler.assembler import Assembler
from board.spec import enforce_storyboard_spec, spec_summary
from judges.rules import blocking_failures, run_all, summarise
from judges.semantic import render_review_note, review_payload
from providers.llm import LlmProvider

MAX_REVISION = 2  # 原资料口径：初审 + 两轮修改，两轮不过转人工


class State(TypedDict, total=False):
    task: Dict[str, Any]
    stage: str
    reason: str
    rules_text: str
    assembly_log: List[dict]
    draft: Dict[str, Any]
    judge_results: List[dict]
    judge_summary: str
    review_note: str
    revision: int
    needs_human: bool
    status: str
    artifact_path: str


def stage_of(task_type: str) -> str:
    return task_type.split(".", 1)[0] if "." in task_type else "generic"


def build_graph(assembler: Assembler, llm: LlmProvider, out_dir, max_revision: int = MAX_REVISION):
    writer = MockWriter(llm, out_dir)

    def router(state: State) -> State:
        task = state["task"]
        stage = stage_of(task["taskType"])
        rules, log = assembler.assemble(task["taskType"], int(task.get("budgetCredit") or 0) * 4 or 4000)
        return {
            "stage": stage,
            "rules_text": rules,
            "assembly_log": log,
            "revision": int(task.get("revisionNo") or 0),
            "needs_human": False,
            "status": "ok",
        }

    def write_node(state: State) -> State:
        task = state["task"]
        draft = writer.write(state["stage"], task["taskType"], state["revision"],
                            state.get("rules_text", ""), task.get("humanComment", ""),
                            task.get("variables") or {}, task.get("runNo", ""))
        # 规格引擎只服务分镜稿：它补的是镜头规格（景别/锚点/时长/运镜）。
        # 以前按 stage 判断，BOARD 阶段所有环节都过一遍，结果时长排布、判据、
        # 道具账本这些产物被塞进 size/anchor 字段，契约对不上，看着像数据串了。
        if state["stage"] == "board" and task["taskType"] == "board.storyboard":
            draft, fixes = enforce_storyboard_spec(draft)
        return {"draft": draft}

    def judge_node(state: State) -> State:
        results = run_all(state["stage"], state["draft"], state["task"]["taskType"])
        summary = summarise(results)
        spec_fixes = state["draft"].get("_specFixes")
        if spec_fixes:
            summary = spec_summary(spec_fixes) + "；" + summary
        return {"judge_results": [r.as_dict() for r in results],
                "judge_summary": summary}

    def reviewer_node(state: State) -> State:
        """机判过了再过一道语义复核。

        P2-3：对五个文本环节接真实语义评审。评审器自身失败返回 None
        （跳过，不阻塞生产）；verdict=fail 才打回进修订回环，warn 放行。
        """
        failed = [r for r in state["judge_results"]
                  if not r["passed"] and r.get("severity", "BLOCK") == "BLOCK"]
        if failed:
            return {"review_note": "复核不通过：" + "；".join(r["message"] for r in failed)}
        step_key = state["task"]["taskType"]
        review = review_payload(step_key, state["draft"], llm)
        note = render_review_note(review, mechanical_ok=True, step_key=step_key)
        if review is not None:
            note = note + f"（消耗 {review.get('tokensOut', 0)} tok）"
        # 语义评审结论并回 judge_summary：不并回去，用户在页面与审计里看不到评审意见
        return {"review_note": note,
                "judge_summary": state.get("judge_summary", "") + "；" + note}

    def reviser_node(state: State) -> State:
        rev = state["revision"] + 1
        task = state["task"]
        draft = writer.revise(state["stage"], task["taskType"], rev, state["draft"],
                              state.get("judge_summary", ""), task.get("humanComment", ""))
        return {"draft": draft, "revision": rev}

    def packer_node(state: State) -> State:
        from agents.writers import write_artifact

        task = state["task"]
        path = write_artifact(out_dir, task["runNo"], task["taskType"], state["revision"], state["draft"])
        status = "insufficient_evidence" if state.get("needs_human") else "ok"
        return {"artifact_path": str(path), "status": status}

    def after_judge(state: State) -> str:
        # 只有 BLOCK 未过才打回；WARN 留痕放行，打回权留给语义评审与人工
        failed = [r for r in state["judge_results"]
                  if not r["passed"] and r.get("severity", "BLOCK") == "BLOCK"]
        if not failed:
            return "reviewer"
        if state["revision"] < max_revision:
            return "reviser"
        return "escalate"

    def after_review(state: State) -> str:
        if "不通过" in state.get("review_note", ""):
            if state["revision"] < max_revision:
                return "reviser"
            return "escalate"
        return "packer"

    def escalate_node(state: State) -> State:
        return {"needs_human": True, "status": "insufficient_evidence",
                "judge_summary": state.get("judge_summary", "") + "；修订轮次用尽，转人工"}

    g = StateGraph(State)
    g.add_node("router", router)
    g.add_node("writer", write_node)
    g.add_node("judge", judge_node)
    g.add_node("reviewer", reviewer_node)
    g.add_node("reviser", reviser_node)
    g.add_node("escalate", escalate_node)
    g.add_node("packer", packer_node)

    g.add_edge(START, "router")
    g.add_edge("router", "writer")
    g.add_edge("writer", "judge")
    g.add_conditional_edges("judge", after_judge,
                            {"reviewer": "reviewer", "reviser": "reviser", "escalate": "escalate"})
    g.add_conditional_edges("reviewer", after_review,
                            {"packer": "packer", "reviser": "reviser", "escalate": "escalate"})
    g.add_edge("reviser", "judge")
    g.add_edge("escalate", "packer")
    g.add_edge("packer", END)

    return g.compile()


def run_task(task: Dict[str, Any], assembler: Assembler, llm: LlmProvider, out_dir) -> Dict[str, Any]:
    graph = build_graph(assembler, llm, out_dir)
    final = graph.invoke({"task": task, "revision": int(task.get("revisionNo") or 0)})
    return final


def to_result_envelope(task: Dict[str, Any], final: Dict[str, Any]) -> Dict[str, Any]:
    """把子图终态压成结果信封。只回状态与引用，不回「下一步干嘛」。"""
    status = final.get("status", "ok")
    draft = final.get("draft") or {}
    ref = None
    if status == "ok" and draft:
        stage = stage_of(task["taskType"])
        ref = {"type": stage, "runNo": task["runNo"], "stepKey": task["taskType"]}
    return {
        "taskId": task["taskId"],
        "status": status,
        "artifactRef": ref,
        "payloadFp": canonical_fp(draft) if draft else canonical_fp({"failed": status}),
        "judgeSummary": final.get("judge_summary", ""),
        "needsHuman": bool(final.get("needs_human")),
    }
