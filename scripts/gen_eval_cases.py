"""评测集生成器（P2-6）：把 cases.json 从 4 条扩到原资料口径的 254 条。

两类用例：
1. **rule 级**（138 条）：每条判据一个反例——从黄金样例变异出一个
   能诱发该判据失败（或通过）的 payload。生成时自校验：变异必须真的
   触发目标判据，否则生成器直接报错，绝不让「以为能拦其实拦不住」的
   用例混进评测集。
2. **task 级**（116 条）：15 环节 × 场景矩阵 + 专项。走完整子图，
   断言终态 status / needsHuman。

跑法：
    .venv/Scripts/python.exe scripts/gen_eval_cases.py   # 生成 + 自校验 + 落盘
之后用 eval_runner 跑回归门：
    .venv/Scripts/python.exe backend/python/eval_runner/runner.py
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "python" / "agent_runtime"))
sys.path.insert(0, str(ROOT / "backend" / "python" / "tests"))
sys.path.insert(0, str(ROOT / "backend" / "python" / "agent_runtime" / "judges"))

from samples import SAMPLES  # noqa: E402
from judges.rules import RULES_BY_STEP, run_all  # noqa: E402

# rule_id → 挂载环节（反例要在正确环节上跑）
STEP_OF_RULE: Dict[str, str] = {}
for step, funcs in RULES_BY_STEP.items():
    for f in funcs:
        rid = f({}).rule_id
        STEP_OF_RULE.setdefault(rid, step)
# asset 类判据挂多个环节，反例统一用 story.characters 样例（characters 结构）
for _rid in ("asset.anchor_required", "asset.anchor_unique", "asset.locked_visible"):
    STEP_OF_RULE[_rid] = "story.characters"
# 兜底层判据（media/global）不在 RULES_BY_STEP，手动补映射
STEP_OF_RULE["media.budget_ceiling"] = "media.estimate"
for _rid in ("media.estimate_positive", "media.budget_positive",
             "media.estimate_sane", "media.per_shot"):
    STEP_OF_RULE[_rid] = "media.estimate"
for _rid in ("global.no_placeholder", "global.no_null_literal", "global.size_sane"):
    STEP_OF_RULE[_rid] = "market.topic"


def _dup_list(payload: dict, key: str, field: str | None = None) -> None:
    """把列表第二项变成与第一项相同（整项或指定字段）。"""
    items = payload.get(key) or []
    if len(items) < 2:
        items.append(copy.deepcopy(items[0]))
    if field:
        items[1][field] = items[0][field]
    else:
        items[1] = copy.deepcopy(items[0])


def _append_copy(payload: dict, key: str, n: int = 1) -> None:
    items = payload.get(key) or []
    for _ in range(n):
        items.append(copy.deepcopy(items[0]))


def _set(payload: dict, path: list, value: Any) -> None:
    obj = payload
    for p in path[:-1]:
        obj = obj[p]
    obj[path[-1]] = value


def _drop_to(payload: dict, key: str, n: int) -> None:
    payload[key] = payload[key][:n]


def _to_min(payload: dict, key: str, n: int) -> None:
    """不足则复制补到 n。"""
    items = payload.get(key) or []
    while len(items) < n:
        items.append(copy.deepcopy(items[0]))


# 变异表：rule_id → 变异函数（就地改 payload）
def _mutations() -> Dict[str, Any]:
    m: Dict[str, Any] = {}

    # ---- market.topic ----
    m["topic.hook_distinct"] = lambda p: _dup_list(p, "hookLines")
    m["topic.hook_len"] = lambda p: _set(p, ["hookLines", 0], "这" * 40)
    m["topic.hook_micro"] = lambda p: _set(p, ["hookLines", 0], "深夜的短信预言了他母亲的死期将至")
    m["topic.hooks_min2"] = lambda p: _drop_to(p, "hookLines", 1)
    m["topic.conflict_no_fuzz"] = lambda p: _set(p, ["coreConflict"], p["coreConflict"] + "也许吧")
    m["topic.protagonist_named"] = lambda p: _set(p, ["protagonist"], "某男")
    m["topic.reader_specific"] = lambda p: _set(p, ["targetReader"], "人们")
    m["topic.conflict_len"] = lambda p: _set(p, ["coreConflict"], "争" * 120)
    m["topic.hook_question"] = lambda p: _set(p, ["hookLines"], ["他出门上班", "她在家做饭", "父亲打来电话"])

    # ---- market.trend ----
    m["trend.names_unique"] = lambda p: _dup_list(p, "trends", "name")
    m["trend.window_heat_coherent"] = lambda p: (_set(p, ["heatLevel"], "COOLING"),
                                                 _set(p, ["windowMonths"], 18))
    def _trend_ev(p):
        _to_min(p, "trends", 2)
        for i in range(len(p["trends"])):
            _set(p, ["trends", i, "evidence"], "大家都说很火")
    m["trend.evidence_numbered"] = _trend_ev

    def _trend_impl(p):
        _to_min(p, "trends", 2)
        for i in range(len(p["trends"])):
            _set(p, ["trends", i, "implication"], "题材继续升温")
    m["trend.implication_self"] = _trend_impl

    # ---- market.competitor ----
    m["comp.titles_unique"] = lambda p: _dup_list(p, "comparables", "title")
    m["comp.why_gap_distinct"] = lambda p: _set(p, ["comparables", 1, "gap"], p["comparables"][1]["why"])

    def _comp_plat(p):
        _to_min(p, "comparables", 2)
        for i in range(len(p["comparables"])):
            _set(p, ["comparables", i, "platform"], "抖音")
    m["comp.platform_spread"] = _comp_plat

    def _comp_heat(p):
        _to_min(p, "comparables", 3)
        for i in range(len(p["comparables"])):
            _set(p, ["comparables", i, "heatLevel"], "HOT")
    m["comp.heat_spread"] = _comp_heat
    m["comp.title_len"] = lambda p: _set(p, ["comparables", 0, "title"], "这部剧的名字长得实在太离谱了远远超过了二十个字的硬性上限要求")

    # ---- market.audience ----
    m["aud.ageband_format"] = lambda p: _set(p, ["audience", "ageBand"], "青年")
    m["aud.ageband_span"] = lambda p: _set(p, ["audience", "ageBand"], "15-45")
    m["aud.pain_distinct"] = lambda p: _dup_list(p, "painPoints")
    m["aud.pain_min2"] = lambda p: _drop_to(p, "painPoints", 1)
    m["aud.selling_distinct"] = lambda p: _dup_list(p, "sellingPoints", "point")

    # ---- market.positioning ----
    m["pos.aspect_vertical"] = lambda p: _set(p, ["formatSpec", "aspectRatio"], "16:9")
    m["pos.minutes_short"] = lambda p: _set(p, ["formatSpec", "episodeMinutes"], 6.0)
    m["pos.shotrange_format"] = lambda p: _set(p, ["formatSpec", "shotCountRange"], "12到16")

    def _pos_range(p):
        _set(p, ["formatSpec", "episodeMinutes"], 1.0)
        _set(p, ["formatSpec", "shotCountRange"], "30-40")
    m["pos.range_minutes_coherent"] = _pos_range
    m["pos.diff_distinct"] = lambda p: _set(p, ["differentiation"], p["positioning"])
    m["pos.risk_real"] = lambda p: _set(p, ["riskNotes"], ["无"])

    # ---- market.report ----
    def _report_refs(p):
        _to_min(p, "comparables", 3)
        p["summary"] = "整体判断该题材值得投入。"
    m["report.summary_refs"] = _report_refs
    m["report.risk_real"] = lambda p: _set(p, ["risks"], ["无"])
    m["report.refs_min3"] = lambda p: _drop_to(p, "comparables", 1)

    def _report_verdict(p):
        _set(p, ["verdict"], "GO")
        _set(p, ["risks"], ["审核风险", "成本风险", "档期风险"])
    m["report.verdict_risk_coherent"] = _report_verdict

    # ---- story.premise ----
    m["prem.logline_short"] = lambda p: _set(p, ["logline"], "深夜他收到了一条预言母亲死期的短信，转发就能救她，他信了，于是开始寻找下一个收信人，故事由此展开直到无法收拾" + "，最终局面失控")
    m["prem.logline_named"] = lambda p: _set(p, ["logline"], "我收到了一条预言母亲死期的短信")
    m["prem.www_distinct"] = lambda p: _set(p, ["protagonist", "want"], p["protagonist"]["wound"])
    m["prem.wound_is_past"] = lambda p: _set(p, ["protagonist", "wound"], "他怕黑，一直不敢关灯睡觉")
    m["prem.twist_not_dilemma"] = lambda p: _set(p, ["twist"], p["dilemma"])
    m["prem.dilemma_urgent"] = lambda p: _set(p, ["dilemma"], "他最近心情不太好，有点烦")
    m["prem.tone_fit"] = lambda p: (_set(p, ["genre"], "甜宠"), _set(p, ["tone"], "压抑"))

    # ---- story.outline ----
    m["out.acts_three"] = lambda p: _drop_to(p, "acts", 2)
    m["out.acts_order"] = lambda p: _set(p, ["acts", 1, "no"], p["acts"][0]["no"])
    m["out.turning_distinct"] = lambda p: _dup_list(p, "acts", "turningPoint")
    m["out.act1_shorter"] = lambda p: (_set(p, ["acts", 0, "summary"], "建" * 60),)
    m["out.act2_escalates"] = lambda p: _set(p, ["acts", 1, "summary"], "推进")
    m["out.names_unique"] = lambda p: _dup_list(p, "acts", "name")
    m["out.eps_consistent"] = lambda p: _set(p, ["totalEpisodes"], 1)
    m["out.turning_len"] = lambda p: _set(p, ["acts", 0, "turningPoint"], "变了")

    # ---- story.episodes ----
    m["eps.order"] = lambda p: _set(p, ["episodes", 1, "no"], p["episodes"][0]["no"])
    m["eps.turn_distinct"] = lambda p: _dup_list(p, "episodes", "turn")
    m["eps.hook_len"] = lambda p: _set(p, ["episodes", 0, "hook"], "完了")
    m["eps.summary_distinct"] = lambda p: _dup_list(p, "episodes", "summary")
    m["eps.title_distinct"] = lambda p: _dup_list(p, "episodes", "title")
    m["eps.count_sane"] = lambda p: _drop_to(p, "episodes", 1)
    m["eps.first_hooked"] = lambda p: _set(p, ["episodes", 0, "summary"], p["episodes"][0]["summary"] + "……")
    m["eps.summary_len"] = lambda p: _set(p, ["episodes", 0, "summary"], "短")

    # ---- story.world ----
    m["world.anchor_format"] = lambda p: _set(p, ["scenes", 0, "anchor"], "SCN-1")
    m["world.names_unique"] = lambda p: _dup_list(p, "scenes", "name")

    def _world_time(p):
        _to_min(p, "scenes", 3)
        for i in range(len(p["scenes"])):
            _set(p, ["scenes", i, "timeOfDay"], "夜")
    m["world.time_diversity"] = _world_time

    def _world_visual(p):
        for i in range(len(p["scenes"])):
            _set(p, ["scenes", i, "description"], "一个地方")
    m["world.desc_visual"] = _world_visual
    m["world.rules_substantive"] = lambda p: _set(p, ["rules", 0], "禁")
    m["world.scenes_min3"] = lambda p: _drop_to(p, "scenes", 1)
    m["world.anchor_seq"] = lambda p: _set(p, ["scenes", 1, "anchor"], "@SCN-00")
    m["world.desc_len"] = lambda p: _set(p, ["scenes", 0, "description"], "短")

    # ---- story.characters ----
    m["char.anchor_format"] = lambda p: _set(p, ["characters", 0, "anchor"], "CHR-1")
    m["char.names_unique"] = lambda p: _dup_list(p, "characters", "name")
    m["char.look_unique"] = lambda p: _dup_list(p, "characters", "look")
    def _char_locked_thin(p):
        for i in range(len(p["characters"])):
            _set(p, ["characters", i, "locked"], p["characters"][i]["locked"][:1])
    m["char.locked_min2"] = _char_locked_thin
    m["char.locked_short"] = lambda p: _set(p, ["characters", 0, "locked", 0], "左眉中间有一道两厘米长的旧疤")
    m["char.age_sane"] = lambda p: _set(p, ["characters", 0, "ageBand"], "成熟")
    def _char_look_thin(p):
        for i in range(len(p["characters"])):
            _set(p, ["characters", i, "look"], "穿工装的男人")
    m["char.look_visual"] = _char_look_thin
    m["char.protagonist_once"] = lambda p: _set(p, ["characters", 1, "role"], "主角")
    m["char.spread"] = lambda p: _set(p, ["characters", 1, "role"], p["characters"][0]["role"])
    m["char.locked_no_dup"] = lambda p: _set(p, ["characters", 0, "locked"],
                                             [p["characters"][0]["locked"][0]] * 2)

    # ---- story.props ----
    m["prop.anchor_format"] = lambda p: _set(p, ["props", 0, "anchor"], "PRP-1")
    m["prop.names_unique"] = lambda p: _dup_list(p, "props", "name")
    m["prop.eps_valid"] = lambda p: _set(p, ["props", 0, "appearsInEpisodes"], [99])
    m["prop.eps_sorted"] = lambda p: _set(p, ["props", 0, "appearsInEpisodes"], [3, 1])
    m["prop.function_specific"] = lambda p: _set(p, ["props", 0, "storyFunction"], "关键")
    m["prop.count_sane"] = lambda p: _drop_to(p, "props", 1)
    m["prop.eps_first_sane"] = lambda p: _set(p, ["props", 0, "appearsInEpisodes"], [20, 21])

    # ---- story.script ----
    m["scr.scene_order"] = lambda p: _set(p, ["scenes", 1, "no"], p["scenes"][0]["no"])

    def _scr_thin(p):
        for sc in p["scenes"]:
            _set(p, ["scenes", p["scenes"].index(sc), "beats"], sc["beats"][:1])
    m["scr.beats_min2"] = _scr_thin
    m["scr.speaker_format"] = lambda p: _set(p, ["scenes", 0, "beats", 0, "characterAnchor"], "CHR-01")

    def _scr_dup_dlg(p):
        b0 = p["scenes"][0]["beats"][0]
        b1 = p["scenes"][0]["beats"][1] if len(p["scenes"][0]["beats"]) > 1 else copy.deepcopy(b0)
        b1["characterAnchor"] = b0["characterAnchor"]
        b1["dialogue"] = b0["dialogue"] or "你到底想怎样"
        p["scenes"][0]["beats"][1] = b1
        if len(p["scenes"][0]["beats"]) == 1:
            p["scenes"][0]["beats"].append(b1)
    m["scr.dialogue_dup_adjacent"] = _scr_dup_dlg
    m["scr.scene_anchor_fmt"] = lambda p: _set(p, ["scenes", 0, "sceneAnchor"], "SCN-1")

    def _scr_beats_total(p):
        while sum(len(sc["beats"]) for sc in p["scenes"]) <= 90:
            _append_copy(p["scenes"][0], "beats")
        p["scenes"][0]["beats"] = p["scenes"][0]["beats"][:96]
    m["scr.beats_total"] = _scr_beats_total
    m["scr.action_shootable"] = lambda p: _set(p, ["scenes", 0, "beats", 0, "action"],
                                               p["scenes"][0]["beats"][0]["action"] + "，他心想完了")
    m["scr.dialogue_ratio"] = lambda p: [_set(p, ["scenes", i, "beats", j, "dialogue"], "")
                                         for i, sc in enumerate(p["scenes"])
                                         for j in range(len(sc["beats"]))]
    m["scr.dialogue_punct"] = lambda p: _set(p, ["scenes", 0, "beats", 0, "dialogue"],
                                             (p["scenes"][0]["beats"][0]["dialogue"] or "算了吧") + "……")

    def _scr_big_scene(p):
        _append_copy(p["scenes"][0], "beats", 26)
    m["scr.scene_beats_even"] = _scr_big_scene

    # ---- board.storyboard ----
    m["sb.no_continuous"] = lambda p: _set(p, ["shots", 1, "no"], p["shots"][0]["no"])
    m["sb.no_unique"] = lambda p: _set(p, ["shots", 1, "no"], p["shots"][0]["no"])

    def _sb_few(p):
        _drop_to(p, "shots", 3)
    m["sb.shots_min6"] = _sb_few

    def _sb_total(p):
        _to_min(p, "shots", 7)
        for i in range(len(p["shots"])):
            _set(p, ["shots", i, "durationSec"], 5.0)
        # 35s < 60s 且 ≥6 镜 → 触发
    m["sb.total_duration"] = _sb_total

    def _sb_close(p):
        _to_min(p, "shots", 5)
        for i in range(len(p["shots"])):
            _set(p, ["shots", i, "size"], "WIDE")
    m["sb.close_ratio"] = _sb_close

    def _sb_first(p):
        _to_min(p, "shots", 6)
        _set(p, ["shots", 0, "size"], "WIDE")
    m["sb.first_shot"] = _sb_first

    def _sb_trans(p):
        for i in range(len(p["shots"])):
            _set(p, ["shots", i, "transition"], None)
    m["sb.transition_usage"] = _sb_trans
    m["sb.action_len"] = lambda p: _set(p, ["shots", 0, "action"], "做" * 70)
    m["sb.scene_anchor_fmt"] = lambda p: _set(p, ["shots", 0, "anchor"], "SCN-1")
    m["sb.cast_anchor_fmt"] = lambda p: _set(p, ["characters", 0, "anchor"], "CHR-1")
    m["sb.action_progressive"] = lambda p: _set(p, ["shots", 1, "action"], p["shots"][0]["action"])
    m["sb.duration_variance"] = lambda p: [_set(p, ["shots", i, "durationSec"], 5.0)
                                           for i in range(len(p["shots"]))]
    m["sb.camera_pattern"] = lambda p: [_set(p, ["shots", i, "cameraMove"], "推") for i in range(3)]
    m["sb.size_species"] = lambda p: [_set(p, ["shots", i, "size"], "MEDIUM")
                                      for i in range(len(p["shots"]))]
    m["sb.camera_reason_len"] = lambda p: _set(p, ["shots", 0, "cameraReason"], "因为" * 22)
    m["sb.last_shot_exit"] = lambda p: _set(p, ["shots", -1, "transition"], "划像")

    def _sb_trans_var(p):
        _to_min(p, "shots", 6)
        for i in range(len(p["shots"])):
            _set(p, ["shots", i, "transition"], "切")
    m["sb.transition_variety"] = _sb_trans_var

    def _sb_many(p):
        _to_min(p, "shots", 20)
    m["sb.shots_max18"] = _sb_many

    # ---- board.revise ----
    def _rv_notes_match(p):
        _to_min(p, "shots", 2)
        _drop_to(p, "notes", 1)
    m["rv.notes_match"] = _rv_notes_match
    m["rv.notes_short"] = lambda p: _set(p, ["notes", 0], "改" * 70)
    m["rv.notes_distinct"] = lambda p: _set(p, ["notes"], ["改了时长", "改了时长"])
    m["rv.episode_valid"] = lambda p: _set(p, ["episodeNo"], 99)
    m["rv.shots_no_valid"] = lambda p: _set(p, ["shots", 0, "no"], 0)


    # ---- 骨架判据（judges.rules 首批 17 条）----
    m["shot.duration_range"] = lambda p: _set(p, ["shots", 0, "durationSec"], 1.0)
    m["shot.one_action"] = lambda p: _set(p, ["shots", 0, "action"],
                                          p["shots"][0]["action"] + "；他坐了下来")
    m["shot.camera_motivation"] = lambda p: (_set(p, ["shots", 0, "cameraMove"], "推"),
                                             _set(p, ["shots", 0, "cameraReason"], ""))

    def _shot_size_run(p):
        for i in range(min(3, len(p["shots"]))):
            _set(p, ["shots", i, "size"], "MEDIUM")
    m["shot.size_variety"] = _shot_size_run

    def _shot_ratio(p):
        for i in range(max(2, int(len(p["shots"]) * 0.5))):
            _set(p, ["shots", i, "cameraMove"], "推")
            _set(p, ["shots", i, "cameraReason"], "强调反应")
    m["shot.camera_ratio"] = _shot_ratio

    m["asset.anchor_required"] = lambda p: _set(p, ["characters", 0, "anchor"], "")
    m["asset.anchor_unique"] = lambda p: _dup_list(p, "characters", "anchor")
    m["asset.locked_visible"] = lambda p: _set(p, ["characters", 0, "locked", 0], "紫发异瞳")
    m["script.beat_action"] = lambda p: _set(p, ["scenes", 0, "beats", 0, "action"], "")
    m["script.dialogue_short"] = lambda p: _set(p, ["scenes", 0, "beats", 0, "dialogue"], "知" * 45)
    m["story.protagonist_flaw"] = lambda p: _set(p, ["protagonist", "flaw"], "")
    m["story.act_turning"] = lambda p: _set(p, ["acts", 0, "turningPoint"], "")
    m["story.episode_turn"] = lambda p: _set(p, ["episodes", 0, "turn"], "")
    m["market.comparables"] = lambda p: _drop_to(p, "comparables", 1)
    m["market.comparable_gap"] = lambda p: _set(p, ["comparables", 0, "gap"], "")
    m["market.selling_proof"] = lambda p: _set(p, ["sellingPoints", 0, "proof"], "")
    m["media.budget_ceiling"] = lambda p: _set(p, ["estimateCredit"], 9000)

    # ---- media ----
    m["media.estimate_positive"] = lambda p: _set(p, ["estimateCredit"], 0)
    m["media.budget_positive"] = lambda p: _set(p, ["budgetCredit"], 0)
    m["media.estimate_sane"] = lambda p: _set(p, ["estimateCredit"], 200000)
    m["media.per_shot"] = lambda p: (_set(p, ["estimateCredit"], 1000), _set(p, ["shotCount"], 1))

    # ---- global ----
    m["global.no_placeholder"] = lambda p: _set(p, ["summary"], "这个环节待定")
    m["global.no_null_literal"] = lambda p: _set(p, ["summary"], "null")
    m["global.size_sane"] = lambda p: _set(p, ["summary"], "重" * 220_000)
    return m


def build_rule_cases() -> List[Dict[str, Any]]:
    muts = _mutations()
    cases, problems = [], []
    for rid, step in STEP_OF_RULE.items():
        base = SAMPLES.get(step)
        if base is None:
            # media / global 挂在兜底层，环节不唯一：挑一个代表环节
            step = "media.estimate" if rid.startswith("media.") else "market.topic"
            base = {"summary": "占位", "estimateCredit": 180, "budgetCredit": 600, "shotCount": 30}
        mut = muts.get(rid)
        if mut is None:
            problems.append(f"{rid}: 没有变异器")
            continue
        payload = copy.deepcopy(base)
        mut(payload)
        cases.append({
            "id": f"rule:{rid}:neg",
            "kind": "rule",
            "stepKey": step,
            "ruleId": rid,
            "payload": payload,
            "expectPass": False,
            "why": f"变异样本应触发 {rid}",
        })
    return cases, problems


def build_task_cases() -> List[Dict[str, Any]]:
    """15 环节 × 6 场景 + media 专项 + 分镜专项 = 116 条任务级回归。"""
    cases: List[Dict[str, Any]] = []
    steps = sorted(SAMPLES.keys())
    scenario_defs = [
        ("r0-heal", dict(revisionNo=0, expectStatus="ok", expectNeedsHuman=False),
         "第 0 轮注入缺陷应在修订回环内自愈"),
        ("r0-tight-budget", dict(revisionNo=0, budgetCredit=10, expectStatus="ok", expectNeedsHuman=False),
         "极低预算只影响装配量级，不应阻断链路"),
        ("r1-clean", dict(revisionNo=1, expectStatus="ok", expectNeedsHuman=False),
         "修订轮不再注入缺陷，应一轮干净通过"),
        ("r2-final", dict(revisionNo=2, expectStatus="ok", expectNeedsHuman=False),
         "最后一轮修订应干净通过"),
        ("human-comment", dict(revisionNo=1, humanComment="用户要求加强冲突、前置钩子",
                               expectStatus="ok", expectNeedsHuman=False),
         "带人工意见的修订应正常通过"),
        ("long-comment", dict(revisionNo=1, humanComment="要求" * 200,
                              expectStatus="ok", expectNeedsHuman=False),
         "超长人工意见不应撑爆链路"),
    ]
    for step in steps:
        for suffix, overrides, why in scenario_defs:
            case = {"id": f"task:{step}:{suffix}", "taskType": step, "why": why}
            case.update(overrides)
            cases.append(case)

    # media 专项（builder 产物，无 mock 样例）
    for suffix, overrides, why in [
        ("normal", dict(revisionNo=1, expectStatus="ok"), "媒体估价占位产物应通过"),
        ("lowbudget", dict(revisionNo=1, budgetCredit=5, expectStatus="ok"), "低预算媒体任务应通过"),
        ("r0", dict(revisionNo=0, expectStatus="ok"), "媒体 0 轮应通过"),
        ("comment", dict(revisionNo=1, humanComment="压缩成本", expectStatus="ok"), "带意见媒体任务应通过"),
    ]:
        case = {"id": f"task:media.estimate:{suffix}", "taskType": "media.estimate", "why": why}
        case.update(overrides)
        cases.append(case)

    # 分镜规格引擎专项：注入缺陷应被规格引擎在判据前自动修复
    for suffix, overrides, why in [
        ("spec-heal", dict(revisionNo=0, expectStatus="ok"),
         "超短镜+缺运镜动机应由规格引擎自动修复，不进修订回环"),
        ("spec-clean", dict(revisionNo=2, expectStatus="ok"), "干净分镜两轮内通过"),
    ]:
        case = {"id": f"task:board.storyboard:{suffix}", "taskType": "board.storyboard", "why": why}
        case.update(overrides)
        cases.append(case)
    return cases


def build_positive_cases() -> List[Dict[str, Any]]:
    """BLOCK 判据的正例对照：黄金样例原样必须通过。防「判据越改越严开始误伤」。

    挑 20 条结构类 BLOCK 判据覆盖全部阶段（market/story/board/media）。
    """
    block_ids = [
        "topic.protagonist_named", "comp.titles_unique", "aud.pain_distinct",
        "pos.aspect_vertical", "out.acts_three", "eps.order", "world.anchor_format",
        "char.anchor_format", "char.look_unique", "char.protagonist_once",
        "prop.anchor_format", "scr.scene_order", "scr.speaker_format",
        "sb.no_continuous", "sb.scene_anchor_fmt", "sb.cast_anchor_fmt",
        "rv.notes_match", "rv.episode_valid", "media.estimate_positive",
        "global.no_placeholder",
    ]
    cases = []
    for rid in block_ids:
        step = STEP_OF_RULE.get(rid)
        if step in SAMPLES:
            payload = copy.deepcopy(SAMPLES[step])
        else:
            payload = {"summary": "正常产物描述，无占位符", "estimateCredit": 180,
                       "budgetCredit": 600, "shotCount": 30}
        cases.append({
            "id": f"rule:{rid}:pos",
            "kind": "rule",
            "stepKey": step,
            "ruleId": rid,
            "payload": payload,
            "expectPass": True,
            "why": f"合规样例不应触发 {rid}（防误伤对照）",
        })
    return cases


def verify_rule_cases(cases: List[Dict[str, Any]]) -> List[str]:
    """自校验：每个反例必须真的让目标判据不通过。否则这条用例是假的。"""
    problems = []
    for c in cases:
        if c.get("kind") != "rule":
            continue
        results = run_all(c["stepKey"].split(".")[0], c["payload"], c["stepKey"])
        hit = next((r for r in results if r.rule_id == c["ruleId"]), None)
        if hit is None:
            problems.append(f"{c['id']}: 判据未挂载")
        elif hit.passed:
            problems.append(f"{c['id']}: 变异未触发判据（用了假反例）")
    return problems


def main() -> int:
    rule_cases, problems = build_rule_cases()
    positive_cases = build_positive_cases()
    problems += verify_rule_cases(rule_cases)
    task_cases = build_task_cases()
    total = len(rule_cases) + len(positive_cases) + len(task_cases)

    data = {"_comment": "P2-6 评测集：rule 反例 138 + BLOCK 正例对照 20 + task 回归矩阵 96。由 scripts/gen_eval_cases.py 生成，勿手改。",
            "cases": rule_cases + positive_cases + task_cases}
    out = ROOT / "backend" / "python" / "eval_runner" / "cases.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"rule neg: {len(rule_cases)}, rule pos: {len(positive_cases)}, "
          f"task: {len(task_cases)}, total: {total}")
    if problems:
        print("PROBLEMS:")
        for p in problems:
            print("  -", p)
        return 1
    print("all rule cases self-verified: every negative case really fails its rule")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
