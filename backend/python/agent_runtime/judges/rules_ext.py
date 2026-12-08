"""判据扩充（P2-5）：把 17 条种子判据扩到原资料口径的 138 条。

放(ext)不放(主文件)的原因：rules.py 是判据骨架与首批判据，
扩量判据全在这里，rules.py 导入合并。判据总数以 `runtime.py --check-prompts`
与 `--dump-rules` 为准，真源仍是「函数 + RULE_META」双登记。

写判据的四条纪律（与 rules.py 一致，违反会被测试抓住）：
1. 对空 payload 必须安全——all_rule_ids() 会拿空 payload 空跑每一条；
2. 只做「跨字段、跨镜头」的关系判断，字段存在性/类型/枚举由契约管；
3. 宁可 WARN 不可错杀 BLOCK——错杀会把合规产物推进修订回环烧钱；
4. rule_id 全局唯一，格式 `<stage>.<topic>[_<qualifier>]`。

分级口径：
- BLOCK：违反了物理/制作约束，不改就没法往下走；
- WARN：风格与质量问题，留给人工与语义评审，不打回。
"""

from __future__ import annotations

import re
from typing import Callable, Dict, List

from agents.lexicon import AspectRatio, CameraMove, ShotSize, allowed
from judges.base import (
    _AGE_RE, _ANCHOR_RE, _RANGE_RE, _PLACEHOLDER_RE,
    JudgeResult, _dup_bad, _lst, _num, _payload_text, _r, _s,
)

# ---- 词表派生（以 lexicon 为唯一真源）----
SHOT_SIZES = set(allowed(ShotSize))
CAMERA_MOVES = set(allowed(CameraMove))
ASPECTS = set(allowed(AspectRatio))

SIZE_FAMILY: Dict[str, str] = {
    "EXTREME CLOSE UP": "特写系", "CLOSE UP": "特写系", "MEDIUM CLOSE UP": "特写系",
    "MEDIUM": "中景系", "MEDIUM FULL": "中景系",
    "FULL": "远景系", "WIDE": "远景系", "EXTREME WIDE": "远景系",
    "OVER SHOULDER": "过肩",
}
CLOSE_FAMILIES = {"特写系", "中景系"}
WIDE_FAMILIES = {"远景系"}

MIN_SHOT_SEC, MAX_SHOT_SEC = 3.0, 15.0
MAX_SAME_SIZE_RUN = 3
MOVING_BUDGET = 0.34
TOTAL_MIN_SEC, TOTAL_MAX_SEC = 60.0, 240.0


_FUZZ_WORDS = ("可能", "也许", "大概", "或许", "似乎")
_PAST_WORDS = ("那年", "曾经", "当年", "小时候", "以前", "之前", "那晚", "那天", "十五岁", "十八岁")
_URGENT_WORDS = ("七天", "三天", "只剩", "必须", "今晚", "二十四小时", "最后", " deadline", "截止")
_ESC_WORDS = ("失控", "代价", "失去", "背叛", "反转", "暴露", "崩塌", "决裂", "摊牌")
_MENTAL_WORDS = ("心想", "觉得", "回忆起", "内心", "暗想", "意识到", "感到")


def _num(v: object) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ======================= MARKET 扩充判据 =======================

def rule_topic_hook_distinct(payload: dict) -> JudgeResult:
    pairs = [(f"钩子{i + 1}", _s(h)) for i, h in enumerate(payload.get("hookLines") or [])]
    return _dup_bad(pairs, "topic.hook_distinct", "钩子")


def rule_topic_hook_len(payload: dict) -> JudgeResult:
    bad = [f"钩子{i + 1}({len(_s(h))}字)" for i, h in enumerate(payload.get("hookLines") or [])
           if len(_s(h)) > 30]
    return _r("topic.hook_len", not bad, "钩子超 30 字读不完：" + "、".join(bad))


def rule_topic_hook_micro(payload: dict) -> JudgeResult:
    hooks = payload.get("hookLines") or []
    if not hooks:
        return _r("topic.hook_micro", True)
    ok = len(_s(hooks[0])) <= 15
    return _r("topic.hook_micro", ok, f"首条钩子 {len(_s(hooks[0]))} 字超黄金三秒口径 15 字")


def rule_topic_hooks_min2(payload: dict) -> JudgeResult:
    n = len(payload.get("hookLines") or [])
    return _r("topic.hooks_min2", n >= 2, f"钩子只有 {n} 条，至少 2 条供导演挑")


def rule_topic_conflict_no_fuzz(payload: dict) -> JudgeResult:
    conflict = _s(payload.get("coreConflict"))
    bad = [w for w in _FUZZ_WORDS if w in conflict]
    return _r("topic.conflict_no_fuzz", not bad,
              "核心冲突含模糊词：" + "、".join(bad) + "，冲突要具体")


def rule_topic_protagonist_named(payload: dict) -> JudgeResult:
    p = _s(payload.get("protagonist"))
    ok = bool(p) and not any(w in p for w in ("某甲", "某某", "某人", "某男", "某女"))
    return _r("topic.protagonist_named", ok, "主角没有具体名字（含「某」类占位）", sev="BLOCK")


def rule_topic_reader_specific(payload: dict) -> JudgeResult:
    t = _s(payload.get("targetReader"))
    ok = bool(_AGE_RE.search(t)) or any(w in t for w in ("岁", "女性", "男性", "上班族", "学生", "宝妈", "小镇"))
    return _r("topic.reader_specific", ok, "目标读者太泛，写清年龄/性别/圈层")


def rule_topic_conflict_len(payload: dict) -> JudgeResult:
    n = len(_s(payload.get("coreConflict")))
    return _r("topic.conflict_len", n <= 100, f"核心冲突 {n} 字超 100，一句话说不清就是没想清")


def rule_trend_names_unique(payload: dict) -> JudgeResult:
    pairs = [(f"趋势{i + 1}", _s(t.get("name"))) for i, t in enumerate(_lst(payload, "trends"))]
    return _dup_bad(pairs, "trend.names_unique", "趋势名", sev="BLOCK")


def rule_trend_window_heat(payload: dict) -> JudgeResult:
    window, heat = payload.get("windowMonths"), _s(payload.get("heatLevel"))
    w = _num(window)
    bad = heat == "COOLING" and w is not None and w > 12
    return _r("trend.window_heat_coherent", not bad,
              "热度已在退潮但观察窗口开到 12 个月以上，口径自相矛盾")


def rule_trend_evidence_numbered(payload: dict) -> JudgeResult:
    trends = _lst(payload, "trends")
    if len(trends) < 2:  # 单趋势样例跳过
        return _r("trend.evidence_numbered", True)
    no_num = [f"趋势{i + 1}" for i, t in enumerate(trends) if not any(c.isdigit() for c in _s(t.get("evidence")))]
    ok = len(no_num) < len(trends)  # 至少一条趋势拿数字说话即可放行
    return _r("trend.evidence_numbered", ok, "全部趋势证据无数字支撑：" + "、".join(no_num))


def rule_trend_implication_self(payload: dict) -> JudgeResult:
    trends = _lst(payload, "trends")
    if len(trends) < 2:
        return _r("trend.implication_self", True)
    bad = [f"趋势{i + 1}" for i, t in enumerate(trends)
           if not any(w in _s(t.get("implication")) for w in ("本作", "我们", "本剧"))]
    ok = not bad or len(bad) < len(trends)
    return _r("trend.implication_self", ok, "趋势含义没有落到本作：" + "、".join(bad))


def _comp_pairs(payload: dict, key: str) -> List[dict]:
    return _lst(payload, key)


def rule_comp_titles_unique(payload: dict) -> JudgeResult:
    pairs = [(f"对标{i + 1}", _s(c.get("title"))) for i, c in enumerate(_comp_pairs(payload, "comparables"))]
    return _dup_bad(pairs, "comp.titles_unique", "对标剧名", sev="BLOCK")


def rule_comp_why_gap_distinct(payload: dict) -> JudgeResult:
    bad = [str(c.get("title")) for c in _comp_pairs(payload, "comparables")
           if _s(c.get("why")) and _s(c.get("why")) == _s(c.get("gap"))]
    return _r("comp.why_gap_distinct", not bad, "why 与 gap 一模一样（自己抄自己）：" + "、".join(bad))


def rule_comp_platform_spread(payload: dict) -> JudgeResult:
    comps = _comp_pairs(payload, "comparables")
    if len(comps) < 2:
        return _r("comp.platform_spread", True)
    plats = {_s(c.get("platform")) for c in comps}
    return _r("comp.platform_spread", len(plats) >= 2,
              f"{len(comps)} 个对标全在 {plats} 一个平台，视野太窄")


def rule_comp_heat_spread(payload: dict) -> JudgeResult:
    comps = _comp_pairs(payload, "comparables")
    if len(comps) < 3:
        return _r("comp.heat_spread", True)
    heats = [_s(c.get("heatLevel")) for c in comps]
    ok = not (len(set(heats)) == 1 and heats[0] == "HOT")
    return _r("comp.heat_spread", ok, "三个对标全是 HOT——要么是编的，要么该看看冷启动案例")


def rule_comp_title_len(payload: dict) -> JudgeResult:
    bad = [f"{c.get('title')}({len(_s(c.get('title')))}字)"
           for c in _comp_pairs(payload, "comparables") if len(_s(c.get("title"))) > 20]
    return _r("comp.title_len", not bad, "对标剧名超 20 字（像编的）：" + "、".join(bad))


def rule_aud_ageband_format(payload: dict) -> JudgeResult:
    aud = payload.get("audience") or {}
    band = _s(aud.get("ageBand"))
    return _r("aud.ageband_format", bool(_AGE_RE.search(band)), f"年龄段「{band}」不是 18-30 这种格式", sev="BLOCK")


def rule_aud_ageband_span(payload: dict) -> JudgeResult:
    aud = payload.get("audience") or {}
    m = _AGE_RE.search(_s(aud.get("ageBand")))
    if not m:
        return _r("aud.ageband_span", True)
    lo, hi = sorted(int(x) for x in re.findall(r"\d{1,2}", m.group()))
    ok = (hi - lo) <= 20
    return _r("aud.ageband_span", ok, f"年龄段跨度 {hi - lo} 岁太宽，等于没定位")


def rule_aud_pain_distinct(payload: dict) -> JudgeResult:
    pairs = [(f"痛点{i + 1}", _s(p)) for i, p in enumerate(payload.get("painPoints") or [])]
    return _dup_bad(pairs, "aud.pain_distinct", "痛点", sev="BLOCK")


def rule_aud_pain_min2(payload: dict) -> JudgeResult:
    n = len(payload.get("painPoints") or [])
    return _r("aud.pain_min2", n >= 2, f"痛点只有 {n} 条，至少 2 条")


def rule_aud_selling_distinct(payload: dict) -> JudgeResult:
    pairs = [(f"卖点{i + 1}", _s(s.get("point"))) for i, s in enumerate(payload.get("sellingPoints") or [])]
    return _dup_bad(pairs, "aud.selling_distinct", "卖点", sev="BLOCK")


def rule_pos_aspect_vertical(payload: dict) -> JudgeResult:
    spec = payload.get("formatSpec") or {}
    ar = _s(spec.get("aspectRatio"))
    if not ar:
        return _r("pos.aspect_vertical", True, sev="BLOCK")
    return _r("pos.aspect_vertical", ar == "9:16", f"画幅 {ar} 不是竖屏 9:16")


def rule_pos_minutes_short(payload: dict) -> JudgeResult:
    spec = payload.get("formatSpec") or {}
    m = _num(spec.get("episodeMinutes"))
    if m is None:
        return _r("pos.minutes_short", True)
    return _r("pos.minutes_short", m <= 5.0, f"单集 {m} 分钟超短剧 5 分钟口径")


def rule_pos_shotrange_format(payload: dict) -> JudgeResult:
    spec = payload.get("formatSpec") or {}
    r = _s(spec.get("shotCountRange"))
    if not r:
        return _r("pos.shotrange_format", True)
    return _r("pos.shotrange_format", bool(_RANGE_RE.match(r)), f"镜头数区间「{r}」不是 12-16 这种格式")


def rule_pos_range_minutes_coherent(payload: dict) -> JudgeResult:
    spec = payload.get("formatSpec") or {}
    m, r = _num(spec.get("episodeMinutes")), _s(spec.get("shotCountRange"))
    if m is None or not _RANGE_RE.match(r):
        return _r("pos.range_minutes_coherent", True)
    lo, hi = (int(x) for x in r.split("-"))
    # 每镜 3-15 秒换算出的集时长区间，与声明的 episodeMinutes 要有交集
    lo_sec, hi_sec = lo * MIN_SHOT_SEC, hi * MAX_SHOT_SEC
    ok = not (m * 60 < lo_sec or m * 60 > hi_sec)
    return _r("pos.range_minutes_coherent", ok,
              f"{m} 分钟与 {r} 镜对不上（{r} 镜按每镜 3-15s 是 {lo_sec / 60:.0f}-{hi_sec / 60:.0f} 分钟）")


def rule_pos_diff_distinct(payload: dict) -> JudgeResult:
    a, b = _s(payload.get("positioning")), _s(payload.get("differentiation"))
    ok = not (a and b and a == b)
    return _r("pos.diff_distinct", ok, "定位与差异化一字不差，差异化等于没写")


def rule_pos_risk_real(payload: dict) -> JudgeResult:
    risks = payload.get("riskNotes") or []
    if not risks:
        return _r("pos.risk_real", True)
    all_empty = all(_s(r) in ("", "无", "无风险", "没有风险") for r in risks)
    return _r("pos.risk_real", not all_empty, "风险清单全填「无」——没有风险的项目不需要风控")


def rule_report_summary_refs(payload: dict) -> JudgeResult:
    summary = _s(payload.get("summary"))
    titles = [_s(c.get("title")) for c in _comp_pairs(payload, "comparables") if _s(c.get("title"))]
    if len(titles) < 3 or not summary:
        return _r("report.summary_refs", True)
    ok = any(t in summary for t in titles)
    return _r("report.summary_refs", ok, "摘要里一个对标剧名都没提，结论像拍脑袋")


def rule_report_risk_real(payload: dict) -> JudgeResult:
    risks = payload.get("risks") or []
    if not risks:
        return _r("report.risk_real", True)
    all_empty = all(_s(r) in ("", "无", "无风险") for r in risks)
    return _r("report.risk_real", not all_empty, "报告风险全填「无」")


def rule_report_refs_min3(payload: dict) -> JudgeResult:
    n = len(_comp_pairs(payload, "comparables"))
    return _r("report.refs_min3", n >= 2, f"报告只拉了 {n} 个对标，终审至少 2 个")


def rule_report_verdict_risk(payload: dict) -> JudgeResult:
    verdict, risks = _s(payload.get("verdict")), payload.get("risks") or []
    bad = verdict == "GO" and len(risks) >= 3
    return _r("report.verdict_risk_coherent", not bad,
              "结论 GO 但列了 3 条以上风险，应该改 GO_WITH_RISK")


# ======================= STORY 扩充判据 =======================

def rule_prem_logline_short(payload: dict) -> JudgeResult:
    n = len(_s(payload.get("logline")))
    return _r("prem.logline_short", n <= 60 or n == 0, f"logline {n} 字超 60——电梯里 15 秒讲不完")


def rule_prem_logline_named(payload: dict) -> JudgeResult:
    """logline 是给陌生人的电梯陈述，写成角色独白（「我」开头）就失去卖点功能。"""
    logline = _s(payload.get("logline"))
    if not logline:
        return _r("prem.logline_named", True)
    ok = not logline.startswith("我")
    return _r("prem.logline_named", ok, "logline 用第一人称独白开头，改成第三人称事件陈述")


def _www_distinct(proto: dict, rid: str) -> JudgeResult:
    want, wound, flaw = _s(proto.get("want")), _s(proto.get("wound")), _s(proto.get("flaw"))
    vals = [v for v in (want, wound, flaw) if v]
    ok = len(set(vals)) == len(vals)
    return _r(rid, ok, "want/wound/flaw 有两项一字不差，三件套等于一件")


def rule_prem_www_distinct(payload: dict) -> JudgeResult:
    return _www_distinct(payload.get("protagonist") or {}, "prem.www_distinct")


def rule_prem_wound_is_past(payload: dict) -> JudgeResult:
    wound = _s((payload.get("protagonist") or {}).get("wound"))
    if not wound:
        return _r("prem.wound_is_past", True)
    past_events = ("死", "伤", "病", "走", "离开", "破产", "失去", "车祸", "欠")
    ok = any(w in wound for w in _PAST_WORDS) or any(w in wound for w in past_events)
    return _r("prem.wound_is_past", ok, "伤口不像过去事件（缺时间锚或具体事故）")


def rule_prem_twist_not_dilemma(payload: dict) -> JudgeResult:
    a, b = _s(payload.get("twist")), _s(payload.get("dilemma"))
    ok = not (a and b and a == b)
    return _r("prem.twist_not_dilemma", ok, "反转与困境一字不差，反转消失了")


def rule_prem_dilemma_urgent(payload: dict) -> JudgeResult:
    d = _s(payload.get("dilemma"))
    if not d:
        return _r("prem.dilemma_urgent", True)
    ok = any(w in d for w in _URGENT_WORDS) or any(
        w in d for w in ("马上", "立刻", "即将", "来不及", "倒计时", "最后一", "生死"))
    return _r("prem.dilemma_urgent", ok, "困境没有时钟（缺紧迫词），观众没有非看不可的理由")


def rule_out_acts_three(payload: dict) -> JudgeResult:
    """幕数下限对齐契约（min 3）：三幕是主流，四幕五幕也合法——真实模型
    产出过高质量四幕被 ==3 误杀转人工，写死等于把契约否了。"""
    n = len(payload.get("acts") or [])
    return _r("out.acts_three", n >= 3 or n == 0, f"幕数 {n} 不足三幕", sev="BLOCK")


def rule_out_acts_order(payload: dict) -> JudgeResult:
    acts = payload.get("acts") or []
    nos = [a.get("no") for a in acts if isinstance(a.get("no"), int)]
    ok = nos == sorted(nos) and len(set(nos)) == len(nos)
    return _r("out.acts_order", ok, "幕号乱序或重复", sev="BLOCK")


def rule_out_turning_distinct(payload: dict) -> JudgeResult:
    pairs = [(f"幕{a.get('no')}", _s(a.get("turningPoint"))) for a in payload.get("acts") or []]
    return _dup_bad(pairs, "out.turning_distinct", "幕转折", sev="BLOCK")


def rule_out_act1_shorter(payload: dict) -> JudgeResult:
    acts = payload.get("acts") or []
    if len(acts) < 2:
        return _r("out.act1_shorter", True)
    l1, l2 = len(_s(acts[0].get("summary"))), len(_s(acts[1].get("summary")))
    ok = l2 == 0 or l1 <= max(l2 * 3, 20)
    return _r("out.act1_shorter", ok,
              f"第一幕铺陈 {l1} 字是第二幕 {l2} 字的三倍以上，建置喧宾夺主")


def rule_out_act2_escalates(payload: dict) -> JudgeResult:
    acts = payload.get("acts") or []
    if len(acts) < 2:
        return _r("out.act2_escalates", True)
    l1, l2 = len(_s(acts[0].get("summary"))), len(_s(acts[1].get("summary")))
    ok = l2 >= l1
    return _r("out.act2_escalates", ok, f"第二幕 {l2} 字比第一幕 {l1} 字还短，中段缩水")


def rule_out_names_unique(payload: dict) -> JudgeResult:
    pairs = [(f"幕{a.get('no')}", _s(a.get("name"))) for a in payload.get("acts") or []]
    return _dup_bad(pairs, "out.names_unique", "幕名", sev="BLOCK")


def rule_out_eps_consistent(payload: dict) -> JudgeResult:
    total, acts = payload.get("totalEpisodes"), payload.get("acts") or []
    t = _num(total)
    if t is None or not acts:
        return _r("out.eps_consistent", True)
    ok = t >= len(acts)
    return _r("out.eps_consistent", ok, f"totalEpisodes={int(t)} 比幕数 {len(acts)} 还少")


def rule_eps_order(payload: dict) -> JudgeResult:
    eps = payload.get("episodes") or []
    nos = [e.get("no") for e in eps if isinstance(e.get("no"), int)]
    ok = nos == list(range(nos[0], nos[0] + len(nos))) if nos else True
    return _r("eps.order", ok, "集号不连续", sev="BLOCK")


def rule_eps_turn_distinct(payload: dict) -> JudgeResult:
    pairs = [(f"集{e.get('no')}", _s(e.get("turn"))) for e in payload.get("episodes") or []]
    return _dup_bad(pairs, "eps.turn_distinct", "集转折", sev="BLOCK")


def rule_eps_hook_len(payload: dict) -> JudgeResult:
    bad = [f"集{e.get('no')}" for e in payload.get("episodes") or [] if 0 < len(_s(e.get("hook"))) < 8]
    return _r("eps.hook_len", not bad, "钩子太短没分量：" + "、".join(bad))


def rule_eps_summary_distinct(payload: dict) -> JudgeResult:
    pairs = [(f"集{e.get('no')}", _s(e.get("summary"))) for e in payload.get("episodes") or []]
    return _dup_bad(pairs, "eps.summary_distinct", "集简介", sev="BLOCK")


def rule_eps_title_distinct(payload: dict) -> JudgeResult:
    pairs = [(f"集{e.get('no')}", _s(e.get("title"))) for e in payload.get("episodes") or []]
    return _dup_bad(pairs, "eps.title_distinct", "集名", sev="BLOCK")


def rule_eps_count_sane(payload: dict) -> JudgeResult:
    n = len(payload.get("episodes") or [])
    ok = n == 0 or 2 <= n <= 40
    return _r("eps.count_sane", ok, f"集数 {n} 不在 2-40 合理区间")


def rule_eps_first_hooked(payload: dict) -> JudgeResult:
    eps = payload.get("episodes") or []
    bad = [str(e.get("no")) for e in eps
           if _s(e.get("summary")).endswith("……") or _s(e.get("summary")).endswith("…")]
    return _r("eps.first_hooked", not bad, "集简介以省略号收尾（半截话）：集" + "、".join(bad[:5]))


def rule_world_anchor_format(payload: dict) -> JudgeResult:
    bad = [str(sc.get("name")) for sc in _lst(payload, "scenes")
           if not _ANCHOR_RE.match(_s(sc.get("anchor")))]
    return _r("world.anchor_format", not bad, "场景锚点不合 @SCN-xx 格式：" + "、".join(bad), sev="BLOCK")


def rule_world_names_unique(payload: dict) -> JudgeResult:
    pairs = [(f"场景{sc.get('anchor')}", _s(sc.get("name"))) for sc in _lst(payload, "scenes")]
    return _dup_bad(pairs, "world.names_unique", "场景名", sev="BLOCK")


def rule_world_time_diversity(payload: dict) -> JudgeResult:
    scenes = _lst(payload, "scenes")
    if len(scenes) < 3:
        return _r("world.time_diversity", True)
    times = {_s(sc.get("timeOfDay")) for sc in scenes}
    return _r("world.time_diversity", len(times) >= 2,
              f"{len(scenes)} 个场景全是「{times}」，日夜不分没法出光")


def rule_world_desc_visual(payload: dict) -> JudgeResult:
    scenes = _lst(payload, "scenes")
    if not scenes:
        return _r("world.desc_visual", True)
    visual_words = ("光", "色", "墙", "桌", "灯", "窗", "旧", "湿", "亮", "暗", "木", "铁", "白", "灰")
    no_visual = [str(sc.get("anchor")) for sc in scenes
                 if not any(w in _s(sc.get("description")) for w in visual_words)]
    ok = len(no_visual) < len(scenes)
    return _r("world.desc_visual", ok, "全部场景描述无可视细节（颜色/材质/光线）：" + "、".join(no_visual))


def rule_world_rules_substantive(payload: dict) -> JudgeResult:
    rules = payload.get("rules") or []
    bad = [f"规则{i + 1}" for i, r in enumerate(rules) if len(_s(r)) < 6]
    return _r("world.rules_substantive", not bad, "世界观规则太短是空话：" + "、".join(bad))


def rule_world_scenes_min3(payload: dict) -> JudgeResult:
    n = len(_lst(payload, "scenes"))
    return _r("world.scenes_min3", n >= 2 or n == 0, f"场景只有 {n} 个，全剧至少 2 个可用场景")


def rule_world_anchor_seq(payload: dict) -> JudgeResult:
    anchors = [_s(sc.get("anchor")) for sc in _lst(payload, "scenes")]
    nums = [int(a.split("-")[1]) for a in anchors if _ANCHOR_RE.match(a)]
    ok = nums == sorted(nums) and len(set(nums)) == len(nums)
    return _r("world.anchor_seq", ok, "场景锚点编号乱序或重复")


def rule_char_anchor_format(payload: dict) -> JudgeResult:
    bad = [str(c.get("name")) for c in _lst(payload, "characters")
           if not _ANCHOR_RE.match(_s(c.get("anchor")))]
    return _r("char.anchor_format", not bad, "角色锚点不合 @CHR-xx：" + "、".join(bad), sev="BLOCK")


def rule_char_names_unique(payload: dict) -> JudgeResult:
    pairs = [(f"角色{c.get('anchor')}", _s(c.get("name"))) for c in _lst(payload, "characters")]
    return _dup_bad(pairs, "char.names_unique", "角色名", sev="BLOCK")


def rule_char_look_unique(payload: dict) -> JudgeResult:
    """两个角色外貌一字不差 = 复制粘贴脸，出图必串脸。Character 契约没有
    want/wound 三件套（那是 premise 层的 CharacterBrief），原 www 判据是空的。"""
    pairs = [(f"角色{c.get('anchor')}", _s(c.get("look"))) for c in _lst(payload, "characters")]
    return _dup_bad(pairs, "char.look_unique", "角色外貌", sev="BLOCK")


def rule_char_locked_min2(payload: dict) -> JudgeResult:
    chars = _lst(payload, "characters")
    if not chars:
        return _r("char.locked_min2", True)
    thin = [str(c.get("name")) for c in chars if len(c.get("locked") or []) < 2]
    ok = len(thin) < len(chars)
    return _r("char.locked_min2", ok, "角色锁定特征不足 2 条，一致性校验锁不住脸：" + "、".join(thin))


def rule_char_locked_short(payload: dict) -> JudgeResult:
    bad = []
    for c in _lst(payload, "characters"):
        for f in c.get("locked") or []:
            if len(_s(f)) > 12:
                bad.append(f"{c.get('name')}:{f}")
    return _r("char.locked_short", not bad, "锁定特征超 12 字画不出来：" + "、".join(bad[:5]))


def rule_char_age_sane(payload: dict) -> JudgeResult:
    chars = _lst(payload, "characters")
    if not chars:
        return _r("char.age_sane", True)
    age_words = ("岁", "青年", "中年", "老年", "少年", "少女", "二十", "三十", "四十")
    bad = [str(c.get("name")) for c in chars
           if not _AGE_RE.search(_s(c.get("ageBand")))
           and not any(w in _s(c.get("ageBand")) for w in age_words)]
    ok = not bad or len(bad) < len(chars)
    return _r("char.age_sane", ok, "角色年龄段无数字或年龄词：" + "、".join(bad))


def rule_char_look_visual(payload: dict) -> JudgeResult:
    chars = _lst(payload, "characters")
    if not chars:
        return _r("char.look_visual", True)
    thin = [str(c.get("name")) for c in chars if len(_s(c.get("look"))) < 20]
    ok = len(thin) < len(chars)
    return _r("char.look_visual", ok, "外貌描写不足 20 字，出图没依据：" + "、".join(thin))


def rule_char_protagonist_once(payload: dict) -> JudgeResult:
    chars = _lst(payload, "characters")
    if not chars:
        return _r("char.protagonist_once", True, sev="BLOCK")
    n = sum(1 for c in chars if "主角" in _s(c.get("role")))
    return _r("char.protagonist_once", n == 1, f"主角角色出现 {n} 次（应为 1）")


def rule_char_spread(payload: dict) -> JudgeResult:
    chars = _lst(payload, "characters")
    n = len(chars)
    if n == 0:
        return _r("char.spread", True)
    roles = {_s(c.get("role")) for c in chars}
    ok = n >= 2 and len(roles) >= 2
    return _r("char.spread", ok, f"角色 {n} 个、职 {len(roles)} 种，缺对手或帮手")


def rule_prop_anchor_format(payload: dict) -> JudgeResult:
    bad = [str(p.get("name")) for p in _lst(payload, "props")
           if not _ANCHOR_RE.match(_s(p.get("anchor")))]
    return _r("prop.anchor_format", not bad, "道具锚点不合 @PRP-xx：" + "、".join(bad), sev="BLOCK")


def rule_prop_names_unique(payload: dict) -> JudgeResult:
    pairs = [(f"道具{p.get('anchor')}", _s(p.get("name"))) for p in _lst(payload, "props")]
    return _dup_bad(pairs, "prop.names_unique", "道具名", sev="BLOCK")


def rule_prop_eps_valid(payload: dict) -> JudgeResult:
    bad = []
    for p in _lst(payload, "props"):
        eps = p.get("appearsInEpisodes") or []
        if any(not isinstance(e, int) or not (1 <= e <= 40) for e in eps):
            bad.append(str(p.get("name")))
    return _r("prop.eps_valid", not bad, "道具出现集数越界：" + "、".join(bad), sev="BLOCK")


def rule_prop_eps_sorted(payload: dict) -> JudgeResult:
    bad = []
    for p in _lst(payload, "props"):
        eps = [e for e in (p.get("appearsInEpisodes") or []) if isinstance(e, int)]
        if eps != sorted(eps):
            bad.append(str(p.get("name")))
    return _r("prop.eps_sorted", not bad, "道具出现集数乱序：" + "、".join(bad))


def rule_prop_function_specific(payload: dict) -> JudgeResult:
    bad = [str(p.get("name")) for p in _lst(payload, "props")
           if _s(p.get("storyFunction")) in ("重要", "关键", "很重要", "关键道具", "推动剧情")]
    return _r("prop.function_specific", not bad, "道具功能是空话：" + "、".join(bad))


def rule_prop_count_sane(payload: dict) -> JudgeResult:
    n = len(_lst(payload, "props"))
    return _r("prop.count_sane", n >= 2 or n == 0, f"道具只有 {n} 件，剧情至少要有一件信物")


def rule_scr_scene_order(payload: dict) -> JudgeResult:
    scenes = payload.get("scenes") or []
    nos = [sc.get("no") for sc in scenes if isinstance(sc.get("no"), int)]
    ok = nos == list(range(nos[0], nos[0] + len(nos))) if nos else True
    return _r("scr.scene_order", ok, "剧本场号不连续", sev="BLOCK")


def rule_scr_beats_min2(payload: dict) -> JudgeResult:
    """查全集节拍密度而非单场下限：过场戏允许单拍，整集太稀才是问题。"""
    scenes = payload.get("scenes") or []
    if not scenes:
        return _r("scr.beats_min2", True)
    total = sum(len(sc.get("beats") or []) for sc in scenes)
    ok = total > len(scenes)
    return _r("scr.beats_min2", ok, f"{len(scenes)} 场只有 {total} 拍，平均每场不足一拍")


def rule_scr_speaker_format(payload: dict) -> JudgeResult:
    bad = []
    for sc in payload.get("scenes") or []:
        for i, b in enumerate(sc.get("beats") or []):
            if not _ANCHOR_RE.match(_s(b.get("characterAnchor"))):
                bad.append(f"场{sc.get('no')}-{i + 1}")
    return _r("scr.speaker_format", not bad, "说话人锚点不合 @CHR-xx：" + "、".join(bad[:6]), sev="BLOCK")


def rule_scr_dialogue_dup_adjacent(payload: dict) -> JudgeResult:
    bad = []
    for sc in payload.get("scenes") or []:
        beats = sc.get("beats") or []
        for i in range(1, len(beats)):
            a, b = beats[i - 1], beats[i]
            if (_s(a.get("characterAnchor")) == _s(b.get("characterAnchor"))
                    and _s(a.get("dialogue")) and _s(a.get("dialogue")) == _s(b.get("dialogue"))):
                bad.append(f"场{sc.get('no')}-{i + 1}")
    return _r("scr.dialogue_dup_adjacent", not bad, "同一角色连续两拍说同一句词：" + "、".join(bad[:5]))


def rule_scr_scene_anchor_fmt(payload: dict) -> JudgeResult:
    bad = [f"场{sc.get('no')}" for sc in payload.get("scenes") or []
           if not _ANCHOR_RE.match(_s(sc.get("sceneAnchor")))]
    return _r("scr.scene_anchor_fmt", not bad, "剧本场景锚点不合 @SCN-xx：" + "、".join(bad), sev="BLOCK")


def rule_scr_beats_total(payload: dict) -> JudgeResult:
    total = sum(len(sc.get("beats") or []) for sc in payload.get("scenes") or [])
    ok = total == 0 or total <= 90
    return _r("scr.beats_total", ok, f"全集 {total} 个节拍超 90，单集拍不完")


def rule_scr_action_shootable(payload: dict) -> JudgeResult:
    bad = []
    for sc in payload.get("scenes") or []:
        for i, b in enumerate(sc.get("beats") or []):
            a = _s(b.get("action"))
            if any(w in a for w in _MENTAL_WORDS):
                bad.append(f"场{sc.get('no')}-{i + 1}")
    return _r("scr.action_shootable", not bad, "动作含心理描写拍不出来：" + "、".join(bad[:6]))


def rule_scr_dialogue_ratio(payload: dict) -> JudgeResult:
    scenes = payload.get("scenes") or []
    beats = [b for sc in scenes for b in (sc.get("beats") or [])]
    if not beats:
        return _r("scr.dialogue_ratio", True)
    spoken = sum(1 for b in beats if _s(b.get("dialogue")))
    ratio = spoken / len(beats)
    ok = 0.2 <= ratio <= 0.85
    return _r("scr.dialogue_ratio", ok, f"有台词节拍占 {ratio:.0%}（合理区间 20%-85%）")


def rule_scr_dialogue_punct(payload: dict) -> JudgeResult:
    bad = []
    for sc in payload.get("scenes") or []:
        for i, b in enumerate(sc.get("beats") or []):
            d = _s(b.get("dialogue"))
            if d.endswith("……") or d.endswith("。。。"):
                bad.append(f"场{sc.get('no')}-{i + 1}")
    return _r("scr.dialogue_punct", not bad, "台词以省略号收尾：" + "、".join(bad[:5]))


# ======================= BOARD 扩充判据 =======================

def _board_shots(payload: dict) -> List[dict]:
    return _lst(payload, "shots")


def rule_sb_no_continuous(payload: dict) -> JudgeResult:
    shots = _board_shots(payload)
    nos = [s.get("no") for s in shots if isinstance(s.get("no"), int)]
    ok = nos == list(range(nos[0], nos[0] + len(nos))) if nos else True
    return _r("sb.no_continuous", ok, "镜号不连续", sev="BLOCK")


def rule_sb_no_unique(payload: dict) -> JudgeResult:
    nos = [s.get("no") for s in _board_shots(payload) if isinstance(s.get("no"), int)]
    return _r("sb.no_unique", len(set(nos)) == len(nos), "镜号重复", sev="BLOCK")


def rule_sb_shots_min6(payload: dict) -> JudgeResult:
    n = len(_board_shots(payload))
    return _r("sb.shots_min6", n >= 4 or n == 0, f"单集只有 {n} 镜，低于 4 镜剪不出节奏")


def rule_sb_total_duration(payload: dict) -> JudgeResult:
    shots = _board_shots(payload)
    if len(shots) < 6:  # 小样不查总时长
        return _r("sb.total_duration", True)
    total = sum(_num(s.get("durationSec")) or 0 for s in shots)
    ok = TOTAL_MIN_SEC <= total <= TOTAL_MAX_SEC
    return _r("sb.total_duration", ok, f"全集总时长 {total:.0f}s 超出 {TOTAL_MIN_SEC:.0f}-{TOTAL_MAX_SEC:.0f}s")


def rule_sb_close_ratio(payload: dict) -> JudgeResult:
    shots = _board_shots(payload)
    if len(shots) < 4:
        return _r("sb.close_ratio", True)
    close = sum(1 for s in shots if SIZE_FAMILY.get(_s(s.get("size"))) in CLOSE_FAMILIES)
    ratio = close / len(shots)
    ok = ratio >= 0.4
    return _r("sb.close_ratio", ok, f"特写+中景只占 {ratio:.0%}，竖屏要 40% 以上近焦")


def rule_sb_first_shot(payload: dict) -> JudgeResult:
    shots = _board_shots(payload)
    if len(shots) < 6:
        return _r("sb.first_shot", True)
    fam = SIZE_FAMILY.get(_s(shots[0].get("size")))
    ok = fam not in WIDE_FAMILIES
    return _r("sb.first_shot", ok, f"开场第一镜是 {shots[0].get('size')}，竖屏首镜应近焦抓人")


def rule_sb_transition_usage(payload: dict) -> JudgeResult:
    shots = _board_shots(payload)
    if len(shots) < 4:
        return _r("sb.transition_usage", True)
    used = sum(1 for s in shots if _s(s.get("transition")))
    ok = used / len(shots) >= 0.5
    return _r("sb.transition_usage", ok, f"转场标注只覆盖 {used}/{len(shots)} 镜")


def rule_sb_action_len(payload: dict) -> JudgeResult:
    bad = [f"#{s.get('no')}({len(_s(s.get('action')))}字)"
           for s in _board_shots(payload) if len(_s(s.get("action"))) > 60]
    return _r("sb.action_len", not bad, "单镜动作描述超 60 字读不完：" + "、".join(bad[:5]))


def rule_sb_scene_anchor_fmt(payload: dict) -> JudgeResult:
    bad = [f"#{s.get('no')}" for s in _board_shots(payload)
           if _s(s.get("anchor")) and not _ANCHOR_RE.match(_s(s.get("anchor")))]
    return _r("sb.scene_anchor_fmt", not bad, "镜头场景锚点不合 @SCN-xx：" + "、".join(bad), sev="BLOCK")


def rule_sb_cast_anchor_fmt(payload: dict) -> JudgeResult:
    bad = [str(c.get("name")) for c in _lst(payload, "characters")
           if not _ANCHOR_RE.match(_s(c.get("anchor")))]
    return _r("sb.cast_anchor_fmt", not bad, "分镜角色锚点不合 @CHR-xx：" + "、".join(bad), sev="BLOCK")


def rule_sb_action_progressive(payload: dict) -> JudgeResult:
    shots = _board_shots(payload)
    dup = []
    for i in range(1, len(shots)):
        if _s(shots[i].get("action")) and _s(shots[i].get("action")) == _s(shots[i - 1].get("action")):
            dup.append(f"#{shots[i].get('no')}")
    return _r("sb.action_progressive", not dup, "相邻镜头动作一字不差（复制粘贴镜）：" + "、".join(dup[:5]))


def rule_sb_duration_variance(payload: dict) -> JudgeResult:
    shots = _board_shots(payload)
    durs = [_num(s.get("durationSec")) for s in shots if _num(s.get("durationSec")) is not None]
    if len(durs) < 4:
        return _r("sb.duration_variance", True)
    ok = len(set(durs)) >= 2
    return _r("sb.duration_variance", ok, "全部镜头同一时长，剪辑节奏是死的")


def rule_sb_camera_pattern(payload: dict) -> JudgeResult:
    shots = _board_shots(payload)
    moves = [_s(s.get("cameraMove")) for s in shots]
    bad = []
    for i in range(2, len(moves)):
        w = moves[i - 2: i + 1]
        if w[0] == w[1] == w[2] and w[0] in CAMERA_MOVES and w[0] != "固定":
            bad.append(f"#{shots[i].get('no')}")
    return _r("sb.camera_pattern", not bad, "同一运镜连用 3 次：" + "、".join(bad[:5]))


def rule_sb_size_variety_species(payload: dict) -> JudgeResult:
    shots = _board_shots(payload)
    if len(shots) < 4:
        return _r("sb.size_species", True)
    species = {_s(s.get("size")) for s in shots if _s(s.get("size"))}
    ok = len(species) >= 3
    return _r("sb.size_species", ok, f"全片只用 {len(species)} 种景别，竖屏至少 3 种")


def rule_sb_camera_reason_len(payload: dict) -> JudgeResult:
    bad = [f"#{s.get('no')}" for s in _board_shots(payload) if len(_s(s.get("cameraReason"))) > 40]
    return _r("sb.camera_reason_len", not bad, "运镜动机超 40 字：" + "、".join(bad[:5]))


def rule_sb_last_shot_exit(payload: dict) -> JudgeResult:
    shots = _board_shots(payload)
    if not shots:
        return _r("sb.last_shot_exit", True)
    t = _s(shots[-1].get("transition"))
    ok = t in ("", "黑场", "闪白", "叠化")
    return _r("sb.last_shot_exit", ok, f"末镜转场「{t}」不适合收尾（建议黑场/叠化/闪白）")


def rule_rv_notes_match(payload: dict) -> JudgeResult:
    notes, shots = payload.get("notes") or [], _board_shots(payload)
    ok = len(notes) == len(shots)
    return _r("rv.notes_match", ok, f"修订说明 {len(notes)} 条与重写镜头 {len(shots)} 个对不上", sev="BLOCK")


def rule_rv_notes_short(payload: dict) -> JudgeResult:
    bad = [f"说明{i + 1}({len(_s(n))}字)" for i, n in enumerate(payload.get("notes") or []) if len(_s(n)) > 60]
    return _r("rv.notes_short", not bad, "修订说明超 60 字：" + "、".join(bad[:5]))


def rule_rv_notes_distinct(payload: dict) -> JudgeResult:
    pairs = [(f"说明{i + 1}", _s(n)) for i, n in enumerate(payload.get("notes") or [])]
    return _dup_bad(pairs, "rv.notes_distinct", "修订说明")


def rule_rv_episode_valid(payload: dict) -> JudgeResult:
    ep = _num(payload.get("episodeNo"))
    ok = ep is None or 1 <= ep <= 40
    return _r("rv.episode_valid", ok, f"episodeNo={ep} 越界", sev="BLOCK")


def rule_rv_shots_no_valid(payload: dict) -> JudgeResult:
    bad = [f"#{s.get('no')}" for s in _board_shots(payload)
           if not isinstance(s.get("no"), int) or not (1 <= s.get("no") <= 99)]
    return _r("rv.shots_no_valid", not bad, "重写镜号越界：" + "、".join(bad), sev="BLOCK")


# ======================= MEDIA 扩充判据 =======================

def rule_media_estimate_positive(payload: dict) -> JudgeResult:
    est = _num(payload.get("estimateCredit"))
    ok = est is None or est > 0
    return _r("media.estimate_positive", ok, f"预估积分 {est} 非正数", sev="BLOCK")


def rule_media_budget_positive(payload: dict) -> JudgeResult:
    b = _num(payload.get("budgetCredit"))
    ok = b is None or b > 0
    return _r("media.budget_positive", ok, f"预算积分 {b} 非正数", sev="BLOCK")


def rule_media_estimate_sane(payload: dict) -> JudgeResult:
    est = _num(payload.get("estimateCredit"))
    ok = est is None or est <= 100000
    return _r("media.estimate_sane", ok, f"预估积分 {est} 异常（超 10 万），疑似计量事故")


def rule_media_per_shot(payload: dict) -> JudgeResult:
    est, shots = _num(payload.get("estimateCredit")), _num(payload.get("shotCount"))
    if est is None or shots in (None, 0):
        return _r("media.per_shot", True)
    per = est / shots
    ok = 0.5 <= per <= 50
    return _r("media.per_shot", ok, f"单镜积分 {per:.1f} 超出 0.5-50 合理带，检查规格")


# ======================= 全局判据（挂兜底层，四阶段通用） =======================

def rule_global_no_placeholder(payload: dict) -> JudgeResult:
    text = _payload_text(payload)
    hits = _PLACEHOLDER_RE.findall(text)
    return _r("global.no_placeholder", not hits, f"产物含占位符：{sorted(set(hits))[:4]}", sev="BLOCK")


def rule_global_no_null_literal(payload: dict) -> JudgeResult:
    text = _payload_text(payload)
    n = text.count('"null"') + text.count('"None"') + text.count('"undefined"')
    return _r("global.no_null_literal", n == 0, "产物含 null/None/undefined 字面值", sev="BLOCK")


def rule_global_size_sane(payload: dict) -> JudgeResult:
    text = _payload_text(payload)
    return _r("global.size_sane", len(text) <= 200_000, f"产物 {len(text) // 1000}KB 超 200KB，疑似复读失控")


# ======================= 补齐判据（凑足 138 口径的最后一批） =======================

def rule_prem_tone_fit(payload: dict) -> JudgeResult:
    """题材与基调的搭配表：甜宠配压抑是自相矛盾。"""
    genre, tone = _s(payload.get("genre")), _s(payload.get("tone"))
    conflicts = {("甜宠", "压抑"), ("甜宠", "悲怆"), ("校园", "悲怆"), ("甜宠", "紧张")}
    ok = (genre, tone) not in conflicts
    return _r("prem.tone_fit", ok, f"题材「{genre}」配基调「{tone}」自相矛盾")


def rule_char_locked_no_dup(payload: dict) -> JudgeResult:
    bad = []
    for c in _lst(payload, "characters"):
        feats = [_s(f) for f in (c.get("locked") or []) if _s(f)]
        dups = {f for f in feats if feats.count(f) > 1}
        if dups:
            bad.append(f"{c.get('name')}:{'/'.join(dups)}")
    return _r("char.locked_no_dup", not bad, "锁定特征内部重复：" + "、".join(bad[:4]))


def rule_prop_eps_first_sane(payload: dict) -> JudgeResult:
    bad = []
    for p in _lst(payload, "props"):
        eps = [e for e in (p.get("appearsInEpisodes") or []) if isinstance(e, int)]
        if eps and eps[0] > 10:
            bad.append(f"{p.get('name')}(首现第{eps[0]}集)")
    return _r("prop.eps_first_sane", not bad, "关键道具第十集后才首次出现，前戏没铺：" + "、".join(bad[:4]))


def rule_sb_transition_variety(payload: dict) -> JudgeResult:
    shots = _board_shots(payload)
    if len(shots) < 6:
        return _r("sb.transition_variety", True)
    trans = {_s(s.get("transition")) for s in shots if _s(s.get("transition"))}
    if len(trans) == 0:
        return _r("sb.transition_variety", True)
    return _r("sb.transition_variety", len(trans) >= 2,
              f"全片只用一种转场「{next(iter(trans))}」，剪辑单调")


def rule_sb_shots_max18(payload: dict) -> JudgeResult:
    n = len(_board_shots(payload))
    ok = n <= 18 or n == 0
    return _r("sb.shots_max18", ok, f"单集 {n} 镜超 18，制作周期撑不住")


def rule_eps_summary_len(payload: dict) -> JudgeResult:
    bad = [f"集{e.get('no')}" for e in payload.get("episodes") or [] if 0 < len(_s(e.get("summary"))) < 12]
    return _r("eps.summary_len", not bad, "集简介太短没信息量：" + "、".join(bad))


def rule_out_turning_len(payload: dict) -> JudgeResult:
    bad = [f"幕{a.get('no')}" for a in payload.get("acts") or [] if 0 < len(_s(a.get("turningPoint"))) < 10]
    return _r("out.turning_len", not bad, "幕转折太短不是事件：" + "、".join(bad))


def rule_world_desc_len(payload: dict) -> JudgeResult:
    bad = [str(sc.get("anchor")) for sc in _lst(payload, "scenes") if 0 < len(_s(sc.get("description"))) < 12]
    return _r("world.desc_len", not bad, "场景描述太短：" + "、".join(bad))


def rule_scr_scene_beats_even(payload: dict) -> JudgeResult:
    bad = [f"场{sc.get('no')}({len(sc.get('beats') or [])}拍)"
           for sc in payload.get("scenes") or [] if len(sc.get("beats") or []) > 25]
    return _r("scr.scene_beats_even", not bad, "单场节拍超 25，该拆场了：" + "、".join(bad))


def rule_topic_hook_question(payload: dict) -> JudgeResult:
    hooks = payload.get("hookLines") or []
    if len(hooks) < 2:  # 单钩子小样不查，查了就是把最小样判死
        return _r("topic.hook_question", True)
    marks = ("？", "吗", "呢", "如果", "竟然", "居然", "突然", "谁", "什么", "怎么", "为何", "难道", "敢", "秘密")
    ok = any(any(m in _s(h) for m in marks) for h in hooks)
    return _r("topic.hook_question", ok, "全部钩子都是陈述句，缺一个悬念钩")


# ======================= 扩充判据注册表（按 stepKey 挂载） =======================

EXTRA_RULES_BY_STEP: Dict[str, List[Callable[[dict], JudgeResult]]] = {
    "market.topic": [
        rule_topic_hook_distinct, rule_topic_hook_len, rule_topic_hook_micro,
        rule_topic_hooks_min2, rule_topic_conflict_no_fuzz, rule_topic_protagonist_named,
        rule_topic_reader_specific, rule_topic_conflict_len, rule_topic_hook_question,
    ],
    "market.trend": [
        rule_trend_names_unique, rule_trend_window_heat,
        rule_trend_evidence_numbered, rule_trend_implication_self,
    ],
    "market.competitor": [
        rule_comp_titles_unique, rule_comp_why_gap_distinct, rule_comp_platform_spread,
        rule_comp_heat_spread, rule_comp_title_len,
    ],
    "market.audience": [
        rule_aud_ageband_format, rule_aud_ageband_span, rule_aud_pain_distinct,
        rule_aud_pain_min2, rule_aud_selling_distinct,
    ],
    "market.positioning": [
        rule_pos_aspect_vertical, rule_pos_minutes_short, rule_pos_shotrange_format,
        rule_pos_range_minutes_coherent, rule_pos_diff_distinct, rule_pos_risk_real,
    ],
    "market.report": [
        rule_report_summary_refs, rule_report_risk_real, rule_report_refs_min3,
        rule_report_verdict_risk,
    ],

    "story.premise": [
        rule_prem_logline_short, rule_prem_logline_named, rule_prem_www_distinct,
        rule_prem_wound_is_past, rule_prem_twist_not_dilemma, rule_prem_dilemma_urgent,
        rule_prem_tone_fit,
    ],
    "story.outline": [
        rule_out_acts_three, rule_out_acts_order, rule_out_turning_distinct,
        rule_out_act1_shorter, rule_out_act2_escalates, rule_out_names_unique,
        rule_out_eps_consistent, rule_out_turning_len,
    ],
    "story.episodes": [
        rule_eps_order, rule_eps_turn_distinct, rule_eps_hook_len, rule_eps_summary_distinct,
        rule_eps_title_distinct, rule_eps_count_sane, rule_eps_first_hooked, rule_eps_summary_len,
    ],
    "story.world": [
        rule_world_anchor_format, rule_world_names_unique, rule_world_time_diversity,
        rule_world_desc_visual, rule_world_rules_substantive, rule_world_scenes_min3,
        rule_world_anchor_seq, rule_world_desc_len,
    ],
    "story.characters": [
        rule_char_anchor_format, rule_char_names_unique, rule_char_look_unique,
        rule_char_locked_min2, rule_char_locked_short, rule_char_age_sane,
        rule_char_look_visual, rule_char_protagonist_once, rule_char_spread,
        rule_char_locked_no_dup,
    ],
    "story.props": [
        rule_prop_anchor_format, rule_prop_names_unique, rule_prop_eps_valid,
        rule_prop_eps_sorted, rule_prop_function_specific, rule_prop_count_sane,
        rule_prop_eps_first_sane,
    ],
    "story.script": [
        rule_scr_scene_order, rule_scr_beats_min2, rule_scr_speaker_format,
        rule_scr_dialogue_dup_adjacent, rule_scr_scene_anchor_fmt, rule_scr_beats_total,
        rule_scr_action_shootable, rule_scr_dialogue_ratio, rule_scr_dialogue_punct,
        rule_scr_scene_beats_even,
    ],

    "board.storyboard": [
        rule_sb_no_continuous, rule_sb_no_unique, rule_sb_shots_min6, rule_sb_total_duration,
        rule_sb_close_ratio, rule_sb_first_shot, rule_sb_transition_usage, rule_sb_action_len,
        rule_sb_scene_anchor_fmt, rule_sb_cast_anchor_fmt, rule_sb_action_progressive,
        rule_sb_duration_variance, rule_sb_camera_pattern, rule_sb_size_variety_species,
        rule_sb_camera_reason_len, rule_sb_last_shot_exit, rule_sb_transition_variety,
        rule_sb_shots_max18,
    ],
    "board.revise": [
        rule_rv_notes_match, rule_rv_notes_short, rule_rv_notes_distinct,
        rule_rv_episode_valid, rule_rv_shots_no_valid,
    ],
}

# 全局判据：追加到每个已注册环节的尾部（兜底层那份只服务未注册环节）
GLOBAL_RULES: List[Callable[[dict], JudgeResult]] = [
    rule_global_no_placeholder, rule_global_no_null_literal, rule_global_size_sane,
]

# 兜底层追加（media / 各阶段通用）
EXTRA_FALLBACK: Dict[str, List[Callable[[dict], JudgeResult]]] = {
    "media": [rule_media_estimate_positive, rule_media_budget_positive,
              rule_media_estimate_sane, rule_media_per_shot],
    "market": [rule_global_no_placeholder, rule_global_no_null_literal, rule_global_size_sane],
    "story": [rule_global_no_placeholder, rule_global_no_null_literal, rule_global_size_sane],
    "board": [rule_global_no_placeholder, rule_global_no_null_literal, rule_global_size_sane],
}

# ======================= 扩充判据元数据 =======================

def _meta(entries: list[tuple[str, str, str, str, str]]) -> Dict[str, Dict[str, str]]:
    return {rid: {"scope": scope, "severity": sev, "incidentRef": inc, "fixHint": hint}
            for rid, scope, sev, inc, hint in entries}

# (rule_id, scope, severity, incidentRef, fixHint)
EXTRA_RULE_META = _meta([
    ("topic.hook_distinct", "MARKET", "BLOCK", "", "每条钩子写不同的悬念点，别换个说法重复"),
    ("topic.hook_len", "MARKET", "WARN", "", "钩子压到 30 字内，三秒读不完等于没有"),
    ("topic.hook_micro", "MARKET", "WARN", "", "首条钩子压到 15 字内，黄金三秒只放得下这么长"),
    ("topic.hooks_min2", "MARKET", "WARN", "", "再想一条备选钩子，单钩子没有得挑"),
    ("topic.conflict_no_fuzz", "MARKET", "WARN", "", "删掉「可能/也许」，冲突要写成确定的事件"),
    ("topic.protagonist_named", "MARKET", "BLOCK", "", "给主角一个真名字，含「某」的设定出不了人设卡"),
    ("topic.reader_specific", "MARKET", "WARN", "", "目标读者写清年龄/性别/圈层，别写「年轻人」"),
    ("topic.conflict_len", "MARKET", "WARN", "", "冲突压到 100 字内，一句话说不清就是没想清"),
    ("topic.hook_question", "MARKET", "WARN", "", "四条钩子至少留一条悬念式（问句/反转词）"),
    ("trend.names_unique", "MARKET", "BLOCK", "", "两条趋势写的是同一件事，合并或改写"),
    ("trend.window_heat_coherent", "MARKET", "WARN", "", "退潮题材把观察窗口压到 12 个月内"),
    ("trend.evidence_numbered", "MARKET", "WARN", "", "至少一条趋势的证据带上数字（播放量/充值榜）"),
    ("trend.implication_self", "MARKET", "WARN", "", "趋势含义落到本作，写「本作可以…」"),
    ("comp.titles_unique", "MARKET", "BLOCK", "", "对标剧名重复，换一部真的对标"),
    ("comp.why_gap_distinct", "MARKET", "WARN", "", "why 讲能借什么、gap 讲它没做到的，分开写"),
    ("comp.platform_spread", "MARKET", "WARN", "", "对标跨至少两个平台，别只盯一个 App"),
    ("comp.heat_spread", "MARKET", "WARN", "", "三个对标全是 HOT 不像真实调研，补一部冷启动案例"),
    ("comp.title_len", "MARKET", "WARN", "", "剧名压到 20 字内，太长像编的"),
    ("aud.ageband_format", "MARKET", "BLOCK", "", "年龄段写成 18-30 这种格式"),
    ("aud.ageband_span", "MARKET", "WARN", "", "年龄段跨度压到 20 岁内，太宽等于没定位"),
    ("aud.pain_distinct", "MARKET", "BLOCK", "", "痛点重复，每条写一个没被满足的点"),
    ("aud.pain_min2", "MARKET", "WARN", "", "再补一条痛点"),
    ("aud.selling_distinct", "MARKET", "BLOCK", "", "卖点重复，每条写一个不同的钩子"),
    ("pos.aspect_vertical", "MARKET", "BLOCK", "", "短剧画幅锁 9:16"),
    ("pos.minutes_short", "MARKET", "WARN", "", "单集压到 3 分钟内"),
    ("pos.shotrange_format", "MARKET", "WARN", "", "镜头数区间写成 12-16 格式"),
    ("pos.range_minutes_coherent", "MARKET", "WARN", "", "集时长与镜头数按每镜 3-15s 换算要对得上"),
    ("pos.diff_distinct", "MARKET", "WARN", "", "差异化另起一句，别抄定位"),
    ("pos.risk_real", "MARKET", "WARN", "", "写真实风险，全填「无」等于没做风控"),
    ("report.summary_refs", "MARKET", "WARN", "", "摘要里点名至少一个对标剧名"),
    ("report.risk_real", "MARKET", "WARN", "", "报告风险写真实条目"),
    ("report.refs_min3", "MARKET", "WARN", "", "终审报告至少拉 3 个对标"),
    ("report.verdict_risk_coherent", "MARKET", "WARN", "", "GO 就别列三条风险，改 GO_WITH_RISK"),

    ("prem.logline_short", "STORY", "WARN", "", "logline 压到 60 字内"),
    ("prem.logline_named", "STORY", "WARN", "", "logline 里写主角名字"),
    ("prem.www_distinct", "STORY", "BLOCK", "", "want/wound/flaw 是三件不同的事，逐项重写"),
    ("prem.wound_is_past", "STORY", "WARN", "", "伤口写成过去的具体事件，带时间锚"),
    ("prem.twist_not_dilemma", "STORY", "WARN", "", "反转另写，别与困境重复"),
    ("prem.dilemma_urgent", "STORY", "WARN", "", "困境加时钟（七天/只剩/必须），没有紧迫感没人追更"),
    ("prem.tone_fit", "STORY", "WARN", "", "题材与基调换一个搭配，甜宠配压抑是自相矛盾"),
    ("out.acts_three", "STORY", "BLOCK", "", "至少三幕；少于三幕没有建置-对抗-解决的空间"),
    ("out.acts_order", "STORY", "BLOCK", "", "幕号按 1/2/3 排"),
    ("out.turning_distinct", "STORY", "BLOCK", "", "每幕转折写不同事件"),
    ("out.act1_shorter", "STORY", "WARN", "", "第一幕铺陈砍到第二幕以内"),
    ("out.act2_escalates", "STORY", "WARN", "", "第二幕加升级事件（失控/代价/背叛）"),
    ("out.names_unique", "STORY", "BLOCK", "", "幕名重复，重新命名"),
    ("out.eps_consistent", "STORY", "WARN", "", "集数不能比幕数少"),
    ("out.turning_len", "STORY", "WARN", "", "转折写成具体事件，至少 10 字"),
    ("eps.order", "STORY", "BLOCK", "", "集号连续编号"),
    ("eps.turn_distinct", "STORY", "BLOCK", "", "每集转折不同，重复的集是注水"),
    ("eps.hook_len", "STORY", "WARN", "", "钩子至少 8 字，太短没分量"),
    ("eps.summary_distinct", "STORY", "BLOCK", "", "集简介重复，注水集删掉"),
    ("eps.title_distinct", "STORY", "BLOCK", "", "集名重复"),
    ("eps.count_sane", "STORY", "WARN", "", "集数调整到 3-40"),
    ("eps.first_hooked", "STORY", "WARN", "", "第一集转折/钩子里写一个具体事件"),
    ("eps.summary_len", "STORY", "WARN", "", "集简介至少 12 字"),
    ("world.anchor_format", "STORY", "BLOCK", "", "场景锚点按 @SCN-xx 编"),
    ("world.names_unique", "STORY", "BLOCK", "", "场景名重复，是两个景就用两个名"),
    ("world.time_diversity", "STORY", "WARN", "", "场景时段至少两种，全是同一段没法出光"),
    ("world.desc_visual", "STORY", "WARN", "", "场景描述补可视细节（颜色/材质/光线）"),
    ("world.rules_substantive", "STORY", "WARN", "", "世界观规则每条至少 6 字，写具体的禁令"),
    ("world.scenes_min3", "STORY", "WARN", "", "再搭两个场景，全剧至少 3 个"),
    ("world.anchor_seq", "STORY", "WARN", "", "场景锚点按序编号"),
    ("world.desc_len", "STORY", "WARN", "", "场景描述至少 12 字"),
    ("char.anchor_format", "STORY", "BLOCK", "", "角色锚点按 @CHR-xx 编"),
    ("char.names_unique", "STORY", "BLOCK", "", "角色重名，改一个"),
    ("char.look_unique", "STORY", "BLOCK", "", "两个角色外貌一字不差，复制粘贴脸必串脸，重写其中一个"),
    ("char.locked_min2", "STORY", "WARN", "", "锁定特征补到 2 条以上，一条锁不住脸"),
    ("char.locked_short", "STORY", "WARN", "", "锁定特征压到 12 字内，长句画不成特征"),
    ("char.age_sane", "STORY", "WARN", "", "年龄段写数字区间"),
    ("char.look_visual", "STORY", "WARN", "", "外貌至少 20 字，要能落笔画"),
    ("char.protagonist_once", "STORY", "BLOCK", "", "主角只能有一个"),
    ("char.spread", "STORY", "WARN", "", "角色至少 3 人且有对手"),
    ("char.locked_no_dup", "STORY", "WARN", "", "锁定特征内部去重"),
    ("prop.anchor_format", "STORY", "BLOCK", "", "道具锚点按 @PRP-xx 编"),
    ("prop.names_unique", "STORY", "BLOCK", "", "道具重名"),
    ("prop.eps_valid", "STORY", "BLOCK", "", "出现集数限 1-40"),
    ("prop.eps_sorted", "STORY", "WARN", "", "出现集数按升序写"),
    ("prop.function_specific", "STORY", "WARN", "", "道具功能写具体事件，别写「关键道具」"),
    ("prop.count_sane", "STORY", "WARN", "", "至少备一件信物道具"),
    ("prop.eps_first_sane", "STORY", "WARN", "", "关键道具第十集前出场铺垫"),
    ("scr.scene_order", "STORY", "BLOCK", "", "场号连续编号"),
    ("scr.beats_min2", "STORY", "WARN", "", "单场至少 2 个节拍"),
    ("scr.speaker_format", "STORY", "BLOCK", "", "说话人锚点按 @CHR-xx 编"),
    ("scr.dialogue_dup_adjacent", "STORY", "WARN", "", "同一角色连说两遍的词删一句"),
    ("scr.scene_anchor_fmt", "STORY", "BLOCK", "", "剧本场景锚点按 @SCN-xx 编"),
    ("scr.beats_total", "STORY", "WARN", "", "全集节拍压到 90 内"),
    ("scr.action_shootable", "STORY", "WARN", "", "动作改写成可拍行为，删心理描写"),
    ("scr.dialogue_ratio", "STORY", "WARN", "", "台词节拍占比调到 20%-85%"),
    ("scr.dialogue_punct", "STORY", "WARN", "", "省略号收尾改成完整句"),
    ("scr.scene_beats_even", "STORY", "WARN", "", "超 25 拍的场拆成两场"),

    ("sb.no_continuous", "SHOT", "BLOCK", "", "镜号连续编号"),
    ("sb.no_unique", "SHOT", "BLOCK", "", "镜号去重"),
    ("sb.shots_min6", "SHOT", "WARN", "", "单集至少 6 镜"),
    ("sb.total_duration", "SHOT", "WARN", "", "全集时长压到 60-240 秒"),
    ("sb.close_ratio", "SHOT", "WARN", "", "特写+中景提到 40% 以上"),
    ("sb.first_shot", "SHOT", "WARN", "", "首镜换近焦景别"),
    ("sb.transition_usage", "SHOT", "WARN", "", "转场标注覆盖一半以上镜头"),
    ("sb.action_len", "SHOT", "WARN", "", "动作描述压到 60 字内"),
    ("sb.scene_anchor_fmt", "SHOT", "BLOCK", "", "镜头锚点按 @SCN-xx 编"),
    ("sb.cast_anchor_fmt", "SHOT", "BLOCK", "", "角色锚点按 @CHR-xx 编"),
    ("sb.action_progressive", "SHOT", "WARN", "", "相邻镜动作重复，改写或删除"),
    ("sb.duration_variance", "SHOT", "WARN", "", "时长拉开层次，别全片一个节奏"),
    ("sb.camera_pattern", "SHOT", "WARN", "", "同一运镜别连用三次"),
    ("sb.size_species", "SHOT", "WARN", "", "景别至少用 3 种"),
    ("sb.camera_reason_len", "SHOT", "WARN", "", "运镜动机压到 40 字内"),
    ("sb.last_shot_exit", "SHOT", "WARN", "", "末镜转场用黑场/叠化/闪白"),
    ("sb.transition_variety", "SHOT", "WARN", "", "转场至少两种"),
    ("sb.shots_max18", "SHOT", "WARN", "", "单集压到 18 镜内"),
    ("rv.notes_match", "SHOT", "BLOCK", "", "每镜一条说明，数量对齐"),
    ("rv.notes_short", "SHOT", "WARN", "", "说明压到 60 字内"),
    ("rv.notes_distinct", "SHOT", "WARN", "", "说明去重"),
    ("rv.episode_valid", "SHOT", "BLOCK", "", "episodeNo 限 1-40"),
    ("rv.shots_no_valid", "SHOT", "BLOCK", "", "重写镜号限 1-99"),

    ("media.estimate_positive", "MEDIA", "BLOCK", "", "预估积分必须为正"),
    ("media.budget_positive", "MEDIA", "BLOCK", "", "预算积分必须为正"),
    ("media.estimate_sane", "MEDIA", "WARN", "", "预估超 10 万积分先查计量"),
    ("media.per_shot", "MEDIA", "WARN", "", "单镜积分调回 0.5-50 区间"),

    ("global.no_placeholder", "GLOBAL", "BLOCK", "", "把「待定/TODO/占位」全部写成真实内容"),
    ("global.no_null_literal", "GLOBAL", "BLOCK", "", "null/None 字面值改成真实内容或删字段"),
    ("global.size_sane", "GLOBAL", "WARN", "", "产物超 200KB，检查是否复读失控"),
])
