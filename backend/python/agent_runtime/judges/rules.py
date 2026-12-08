"""机判：能机器判的先机器判，判不了的留给 LLM 复核。

第一期只落少量可执行判据（够验证「初审 → 打回 → 修订」闭环），
原资料的 138 条判据在第二期补齐；每条判据都带 id，便于 eval 用例引用。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List

MIN_SHOT_SEC, MAX_SHOT_SEC = 3.0, 15.0


@dataclass
class JudgeResult:
    rule_id: str
    passed: bool
    message: str = ""

    def as_dict(self) -> dict:
        return {"ruleId": self.rule_id, "passed": self.passed, "message": self.message}


def _shots(payload: dict) -> List[dict]:
    v = payload.get("shots")
    return v if isinstance(v, list) else []


# ---- 单条判据 ----

def rule_shot_duration(payload: dict) -> JudgeResult:
    bad = [f"#{s.get('no')}={s.get('durationSec')}s" for s in _shots(payload)
           if not (MIN_SHOT_SEC <= float(s.get("durationSec") or 0) <= MAX_SHOT_SEC)]
    return JudgeResult("shot.duration_range", not bad,
                       "" if not bad else "时长越界：" + "、".join(bad))


def rule_one_action(payload: dict) -> JudgeResult:
    bad = [f"#{s.get('no')}" for s in _shots(payload)
           if len([a for a in str(s.get("action", "")).replace("；", ";").split(";") if a.strip()]) > 1]
    return JudgeResult("shot.one_action", not bad,
                       "" if not bad else "一镜多动作：" + "、".join(bad))


def rule_camera_motivation(payload: dict) -> JudgeResult:
    bad = [f"#{s.get('no')}" for s in _shots(payload)
           if s.get("cameraMove") not in (None, "", "固定") and not s.get("cameraReason")]
    return JudgeResult("shot.camera_motivation", not bad,
                       "" if not bad else "运镜缺动机：" + "、".join(bad))


def rule_anchor_bound(payload: dict) -> JudgeResult:
    chars = payload.get("characters") or []
    bad = [str(c.get("name")) for c in chars if not c.get("anchor")]
    return JudgeResult("asset.anchor_required", not bad,
                       "" if not bad else "角色缺锚点：" + "、".join(bad))


def rule_budget_ceiling(payload: dict) -> JudgeResult:
    est, cap = payload.get("estimateCredit"), payload.get("budgetCredit")
    ok = est is None or cap is None or float(est) <= float(cap)
    return JudgeResult("media.budget_ceiling", ok,
                       "" if ok else f"预估 {est} 超预算 {cap}")


def rule_outline_turns(payload: dict) -> JudgeResult:
    eps = payload.get("episodes") or []
    bad = [str(e.get("no")) for e in eps if not e.get("turn")]
    return JudgeResult("story.episode_turn", not bad,
                       "" if not bad else "分集缺转折：" + "、".join(bad))


def rule_report_sources(payload: dict) -> JudgeResult:
    refs = payload.get("comparables") or []
    return JudgeResult("market.comparables", len(refs) >= 2,
                       "" if len(refs) >= 2 else f"对标作品只有 {len(refs)} 个，至少 2 个")


RULES: Dict[str, List[Callable[[dict], JudgeResult]]] = {
    "market": [rule_report_sources],
    "story": [rule_outline_turns],
    "board": [rule_shot_duration, rule_one_action, rule_camera_motivation, rule_anchor_bound],
    "media": [rule_budget_ceiling],
}


def run_all(stage: str, payload: dict) -> List[JudgeResult]:
    return [f(payload) for f in RULES.get(stage, [])]


def summarise(results: List[JudgeResult]) -> str:
    failed = [r for r in results if not r.passed]
    if not results:
        return "无适用判据"
    if not failed:
        return f"判据 {len(results)}/{len(results)} 通过"
    return f"判据 {len(results) - len(failed)}/{len(results)} 通过；" + \
           "；".join(f"{r.rule_id}: {r.message}" for r in failed)
