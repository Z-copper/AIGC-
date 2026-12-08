"""机判：能机器判的先机器判，判不了的留给 LLM 复核。

**判据挂在哪里**：按 stepKey 精确挂，而不是按阶段。
一期「所有 market 环节共用一份 payload 结构」时按阶段挂没问题；
P2-2 把环节拆开之后，`market.topic` 的产物里根本没有 `comparables` 字段，
再按阶段挂就会把一个合规产物判成失败。所以 `RULES_BY_STEP` 才是主索引，
`RULES` 只作为未登记环节的兜底。

**判据该管什么**：Pydantic 契约已经保证了字段存在、类型对、枚举合法、长度达标。
机判再去查一遍这些是浪费。机判真正的价值在契约管不了的地方：
一镜多动作、运镜缺动机、锚点重复、景别连着不变、集数对不上。
所以这里的判据大多是「跨字段、跨镜头」的关系判据。

原资料的 138 条在 P2-5 补齐；这里只落能立刻执行、且有真实价值的那批。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List

MIN_SHOT_SEC, MAX_SHOT_SEC = 3.0, 15.0
MAX_SAME_SIZE_RUN = 3  # 连续同景别超过这个数就腻了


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


def _clauses(shot: dict) -> List[str]:
    """按分号/句号切动作分句。

    **故意不按逗号切。** 中文的动作描写必然用逗号连修饰：
    「周敬之垂下眼，一只手按住腰间的钥匙串」是一个镜头能拍完的连续动作，
    按逗号切会把满篇正常描写判成「一镜多动作」，一期实测 25 镜里误伤 10 镜。
    分号是作者明确表示「这是两件事」的记号，只认它。
    """
    raw = str(shot.get("action", "")).replace("；", ";").replace("。", ";")
    return [a for a in raw.split(";") if a.strip()]


# ---- 分镜判据 ----

def rule_shot_duration(payload: dict) -> JudgeResult:
    bad = [f"#{s.get('no')}={s.get('durationSec')}s" for s in _shots(payload)
           if not (MIN_SHOT_SEC <= float(s.get("durationSec") or 0) <= MAX_SHOT_SEC)]
    return JudgeResult("shot.duration_range", not bad,
                       "" if not bad else "时长越界：" + "、".join(bad))


def rule_one_action(payload: dict) -> JudgeResult:
    bad = [f"#{s.get('no')}" for s in _shots(payload) if len(_clauses(s)) > 1]
    return JudgeResult("shot.one_action", not bad,
                       "" if not bad else "一镜多动作：" + "、".join(bad))


def rule_camera_motivation(payload: dict) -> JudgeResult:
    bad = [f"#{s.get('no')}" for s in _shots(payload)
           if s.get("cameraMove") not in (None, "", "固定") and not str(s.get("cameraReason") or "").strip()]
    return JudgeResult("shot.camera_motivation", not bad,
                       "" if not bad else "运镜缺动机：" + "、".join(bad))


def rule_size_variety(payload: dict) -> JudgeResult:
    """连续同景别。契约管不了这个——它是个跨镜头的关系。"""
    sizes = [str(s.get("size", "")) for s in _shots(payload)]
    bad = []
    run = 1
    for i in range(1, len(sizes)):
        run = run + 1 if sizes[i] == sizes[i - 1] else 1
        if run == MAX_SAME_SIZE_RUN:
            bad.append(f"#{_shots(payload)[i].get('no')}")
    return JudgeResult("shot.size_variety", not bad,
                       "" if not bad else f"连续 {MAX_SAME_SIZE_RUN} 镜同景别：" + "、".join(bad))


def rule_camera_ratio(payload: dict) -> JudgeResult:
    """有动机的运镜不应超过三分之一。全是运动镜头看起来像幻灯片加特效。"""
    shots = _shots(payload)
    if len(shots) < 3:
        return JudgeResult("shot.camera_ratio", True, "")
    moving = [s for s in shots if s.get("cameraMove") not in (None, "", "固定")]
    ratio = len(moving) / len(shots)
    return JudgeResult("shot.camera_ratio", ratio <= 0.34,
                       "" if ratio <= 0.34 else
                       f"运动镜头占 {len(moving)}/{len(shots)}={ratio:.0%}，超过 1/3")


# ---- 资产判据 ----

def rule_anchor_bound(payload: dict) -> JudgeResult:
    chars = payload.get("characters") or []
    bad = [str(c.get("name")) for c in chars if not c.get("anchor")]
    return JudgeResult("asset.anchor_required", not bad,
                       "" if not bad else "角色缺锚点：" + "、".join(bad))


def rule_anchor_unique(payload: dict) -> JudgeResult:
    """锚点重复是下游出图的硬故障：两个角色共用一个锚点，出图时必然串脸。"""
    seen: Dict[str, int] = {}
    for key in ("characters", "scenes", "props"):
        for item in payload.get(key) or []:
            a = str(item.get("anchor") or "").strip()
            if a:
                seen[a] = seen.get(a, 0) + 1
    dup = [a for a, n in seen.items() if n > 1]
    return JudgeResult("asset.anchor_unique", not dup,
                       "" if not dup else "锚点重复：" + "、".join(dup))


def _overlaps(feature: str, look: str) -> bool:
    """特征与外貌描述是否指向同一处。

    这条判据踩过两次坑，都是字面匹配的锅：
      - 「左眉旧疤」对「左眉骨上一道旧疤」——二字片段匹配能过；
      - 「驼背」对「背驼得厉害」——词序一调，二字片段全废。
    中文同义改写和语序调换太常见，任何基于字面位置的匹配都会被它打死。

    所以改成**字符覆盖率**：特征里的字有六成出现在描述里，就算对上了。
    「驼背」两字都在 → 100%；「墨玉扳指」如果描述里压根没提 → 0%，抓得住。
    宁可漏判，不可错杀：漏判由 P2-3 的语义评审兜，错杀会让整条环节转人工。
    """
    if not feature:
        return True
    if feature in look:
        return True
    chars = [c for c in feature if c.strip()]
    if not chars:
        return True
    hit = sum(1 for c in chars if c in look)
    return hit / len(chars) >= 0.6


def rule_locked_look_consistency(payload: dict) -> JudgeResult:
    """locked 里的特征必须在外貌描述里有痕迹，否则一致性校验锁的是空气。"""
    bad = []
    for c in payload.get("characters") or []:
        look = str(c.get("look") or "")
        for feat in c.get("locked") or []:
            if not _overlaps(str(feat), look):
                bad.append(f"{c.get('name')}.{feat}")
    return JudgeResult("asset.locked_visible", not bad,
                       "" if not bad else "锁定特征未写进外貌：" + "、".join(bad[:6]))


# ---- 剧本判据 ----

def rule_beat_action(payload: dict) -> JudgeResult:
    bad = []
    for sc in payload.get("scenes") or []:
        for i, b in enumerate(sc.get("beats") or []):
            if not str(b.get("action") or "").strip():
                bad.append(f"场{sc.get('no')}-{i + 1}")
    return JudgeResult("script.beat_action", not bad,
                       "" if not bad else "节拍缺动作：" + "、".join(bad[:6]))


def rule_dialogue_short(payload: dict) -> JudgeResult:
    """竖屏一屏只放得下十几个字，长台词观众不看。"""
    bad = []
    for sc in payload.get("scenes") or []:
        for b in sc.get("beats") or []:
            d = str(b.get("dialogue") or "")
            if len(d) > 40:
                bad.append(f"{b.get('characterAnchor')}({len(d)}字)")
    return JudgeResult("script.dialogue_short", not bad,
                       "" if not bad else "台词过长：" + "、".join(bad[:6]))


# ---- 故事判据 ----

def rule_outline_turns(payload: dict) -> JudgeResult:
    eps = payload.get("episodes") or []
    bad = [str(e.get("no")) for e in eps if not e.get("turn")]
    return JudgeResult("story.episode_turn", not bad,
                       "" if not bad else "分集缺转折：" + "、".join(bad))


def rule_acts_turning(payload: dict) -> JudgeResult:
    acts = payload.get("acts") or []
    bad = [str(a.get("no")) for a in acts if not str(a.get("turningPoint") or "").strip()]
    return JudgeResult("story.act_turning", not bad,
                       "" if not bad else "幕缺转折点：" + "、".join(bad))


def rule_premise_flaw(payload: dict) -> JudgeResult:
    """主角缺陷是这个故事的引擎，没有缺陷的 logline 基本靠巧合推进。"""
    proto = payload.get("protagonist") or {}
    ok = bool(str(proto.get("flaw") or "").strip())
    return JudgeResult("story.protagonist_flaw", ok,
                       "" if ok else "主角没有致命缺陷")


# ---- 市场判据 ----

def rule_report_sources(payload: dict) -> JudgeResult:
    refs = payload.get("comparables") or []
    return JudgeResult("market.comparables", len(refs) >= 2,
                       "" if len(refs) >= 2 else f"对标作品只有 {len(refs)} 个，至少 2 个")


def rule_comparable_gap(payload: dict) -> JudgeResult:
    """对标必须有 gap。只抄不找缺口，差异化就无从谈起。"""
    bad = [str(c.get("title")) for c in payload.get("comparables") or []
           if not str(c.get("gap") or "").strip()]
    return JudgeResult("market.comparable_gap", not bad,
                       "" if not bad else "对标没写缺口：" + "、".join(bad))


def rule_selling_proof(payload: dict) -> JudgeResult:
    bad = [str(s.get("point")) for s in payload.get("sellingPoints") or []
           if not str(s.get("proof") or "").strip()]
    return JudgeResult("market.selling_proof", not bad,
                       "" if not bad else "卖点没有证据：" + "、".join(bad))


# ---- 媒体判据 ----

def rule_budget_ceiling(payload: dict) -> JudgeResult:
    est, cap = payload.get("estimateCredit"), payload.get("budgetCredit")
    ok = est is None or cap is None or float(est) <= float(cap)
    return JudgeResult("media.budget_ceiling", ok,
                       "" if ok else f"预估 {est} 超预算 {cap}")


_SHOTS_RULES = [rule_shot_duration, rule_one_action, rule_camera_motivation,
                rule_size_variety, rule_camera_ratio]

# 主索引：按 stepKey 精确挂载
RULES_BY_STEP: Dict[str, List[Callable[[dict], JudgeResult]]] = {
    "market.topic": [],
    "market.trend": [],
    "market.competitor": [rule_report_sources, rule_comparable_gap],
    "market.audience": [rule_selling_proof],
    "market.positioning": [],
    "market.report": [rule_report_sources, rule_comparable_gap],

    "story.premise": [rule_premise_flaw],
    "story.outline": [rule_acts_turning],
    "story.episodes": [rule_outline_turns],
    "story.world": [rule_anchor_unique],
    "story.characters": [rule_anchor_bound, rule_anchor_unique, rule_locked_look_consistency],
    "story.props": [rule_anchor_unique],
    "story.script": [rule_beat_action, rule_dialogue_short],

    "board.storyboard": _SHOTS_RULES + [rule_anchor_bound],
    "board.revise": _SHOTS_RULES,
}

# 兜底：未登记环节按阶段走。保留是为了 media 等非文本环节还能被检查。
RULES: Dict[str, List[Callable[[dict], JudgeResult]]] = {
    "market": [rule_report_sources],
    "story": [rule_outline_turns],
    "board": _SHOTS_RULES + [rule_anchor_bound],
    "media": [rule_budget_ceiling],
}


def run_all(stage: str, payload: dict, step_key: str = "") -> List[JudgeResult]:
    funcs = RULES_BY_STEP.get(step_key) if step_key else None
    if funcs is None:
        funcs = RULES.get(stage, [])
    return [f(payload) for f in funcs]


def summarise(results: List[JudgeResult]) -> str:
    failed = [r for r in results if not r.passed]
    if not results:
        return "无适用判据"
    if not failed:
        return f"判据 {len(results)}/{len(results)} 通过"
    return f"判据 {len(results) - len(failed)}/{len(results)} 通过；" + \
           "；".join(f"{r.rule_id}: {r.message}" for r in failed)


def all_rule_ids() -> List[str]:
    """给自检与前端「质量规矩」页用：列出所有已落地的判据 id。

    判据函数对空 payload 都必须安全（这是写判据的约定），所以直接空跑一次取 id。
    """
    ids = set()
    for fs in list(RULES_BY_STEP.values()) + list(RULES.values()):
        for f in fs:
            ids.add(f({}).rule_id)
    return sorted(ids)
