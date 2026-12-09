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

from judges.rules_ext import EXTRA_FALLBACK, EXTRA_RULE_META, EXTRA_RULES_BY_STEP, GLOBAL_RULES

MIN_SHOT_SEC, MAX_SHOT_SEC = 3.0, 15.0
MAX_SAME_SIZE_RUN = 3  # 连续同景别超过这个数就腻了


from judges.base import JudgeResult  # noqa: F401  公共层，保持向后兼容的再导出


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


# ---- 确定性环节的判据：判「算得对不对」，不判文采 ----
# 这几个环节没有文字产出。以前它们在 RULES_BY_STEP 里没有登记，只能走阶段兜底，
# 被 _SHOTS_RULES 当成分镜稿检查——时长排布里根本没有 size 字段，
# rule_size_variety 读到空值就报「连续 3 镜同景别」，两轮打回转人工。

def rule_assets_kinds(payload: dict) -> JudgeResult:
    """资产登记至少要有角色和场景，否则后面的分镜没东西可挂。"""
    kinds = {str(a.get("kind") or "") for a in payload.get("assets") or []}
    missing = [k for k in ("角色", "场景") if k not in kinds]
    return JudgeResult("assets.kinds", not missing,
                       "" if not missing else "资产登记缺类别：" + "、".join(missing))


def rule_anchor_check_clean(payload: dict) -> JudgeResult:
    """锚点校验自己报了问题就不该放行——这是它存在的全部意义。"""
    issues = payload.get("issues") or []
    msg = "" if not issues else "锚点问题：" + "；".join(
        f"{i.get('anchor')} {i.get('problem')}" for i in issues[:5])
    return JudgeResult("anchor.clean", not issues, msg)


def rule_timing_total(payload: dict) -> JudgeResult:
    """单集总时长落在 30-150 秒之外，要么算错了，要么分镜本身有问题。"""
    total = float(payload.get("totalSec") or 0)
    ok = 30.0 <= total <= 150.0
    return JudgeResult("timing.total_sec", ok,
                       "" if ok else f"总时长 {total:g}s 不在 30-150 秒区间")


def rule_judge_no_fail(payload: dict) -> JudgeResult:
    """分镜判据自查有失败项，说明分镜稿本身没达标。"""
    failed = int(payload.get("failed") or 0)
    return JudgeResult("judge.no_failure", failed == 0,
                       "" if failed == 0 else f"分镜仍有 {failed} 项判据未过")


def rule_props_present(payload: dict) -> JudgeResult:
    items = payload.get("props") or []
    return JudgeResult("props.present", bool(items), "" if items else "道具账本为空")


# ---- 出图 / 出片 / 后期：这三类环节的判据只管「是不是真东西」 ----
# mock:// 允许通过（离线回归要跑得通），但要能一眼看出它是占位。

def _artifact_url_ok(url) -> bool:
    s = str(url or "")
    return s.startswith("/artifacts/") or s.startswith("mock://")


def rule_refimage_real(payload: dict) -> JudgeResult:
    chars = payload.get("characters") or []
    if not chars:
        return JudgeResult("refimage.characters", False, "定妆图没有角色")
    bad = [c.get("anchor") or "?" for c in chars
           if not _artifact_url_ok((c.get("views") or {}).get("FRONT"))]
    return JudgeResult("refimage.views", not bad,
                       "" if not bad else f"缺少正面图：{bad[:3]}")


def rule_firstframe_present(payload: dict) -> JudgeResult:
    frames = payload.get("frames") or []
    if not frames:
        return JudgeResult("firstframe.present", False, "首帧图为空")
    bad = [f.get("shotNo") for f in frames if not _artifact_url_ok(f.get("url"))]
    return JudgeResult("firstframe.urls", not bad,
                       "" if not bad else f"镜号 {bad[:5]} 的图地址不合法")


def rule_clips_present(payload: dict) -> JudgeResult:
    clips = payload.get("clips") or []
    if not clips:
        return JudgeResult("clips.present", False, "没有出片片段")
    bad_url = [c.get("shotNo") for c in clips if not _artifact_url_ok(c.get("url"))]
    if bad_url:
        return JudgeResult("clips.urls", False, f"镜号 {bad_url[:5]} 的片段地址不合法")
    bad_sec = [c.get("shotNo") for c in clips
               if float(c.get("durationSec") or 0) not in (5.0, 10.0)]
    return JudgeResult("clips.duration", not bad_sec,
                       "" if not bad_sec else f"镜号 {bad_sec[:5]} 不在 5/10 秒档")


def rule_voiceover_honest(payload: dict) -> JudgeResult:
    """配音有两态：只出清单（not-wired）或真合成（dreamina-tts），不许含糊。"""
    if "voiceoverItems" not in payload:
        return JudgeResult("audio.items", False, "没有配音清单字段")

    tts = payload.get("tts")
    items = payload.get("voiceoverItems") or []

    if tts == "dreamina-tts":
        bad = [i.get("sceneNo") for i in items
               if i.get("status") != "已配音" or not _artifact_url_ok(i.get("audioUrl"))]
        return JudgeResult("audio.synth", not bad,
                           "" if not bad else f"有已合成项缺音频地址：{bad[:3]}")
    if tts == "not-wired":
        pending = [i for i in items if i.get("status") != "待配音"]
        return JudgeResult("audio.plan", not pending,
                           "" if not pending else "未接 TTS 却把配音项标成已完成")
    if tts == "nothing-to-say":
        return JudgeResult("audio.empty", True, "全片无台词")
    return JudgeResult("audio.status", False, f"配音状态不明确：{tts}")


def rule_identity_honest(payload: dict) -> JudgeResult:
    """没有比对能力时可以不过，但不能编一份「已核对一致」。"""
    kind = payload.get("identityCheck")
    if not kind:
        return JudgeResult("identity.declared", False, "没有声明比对方式")
    if kind == "not-wired" and payload.get("drifted"):
        return JudgeResult("identity.no_fake", False, "未接入比对却给出了漂移清单")

    if kind in ("dhash-frame", "face-region"):
        if payload.get("maxDistance") in (None, ""):
            return JudgeResult("identity.threshold", False, "比对没有给出阈值")
        known = {i.get("shotNo") for i in (payload.get("items") or [])}
        stray = [d for d in (payload.get("drifted") or []) if d not in known]
        if stray:
            return JudgeResult("identity.drift_refs", False, f"漂移镜号不在本批里：{stray[:5]}")

    if kind == "face-region":
        # 声明了人脸比对，就必须真有一个后端在算；否则等于把 dHash 冒充成人脸识别
        backend = str(payload.get("backend") or "")
        if not backend or backend == "none":
            return JudgeResult("identity.backend", False, "声明人脸比对但没有可用后端")
        # 同一个镜号不能既「没检出人脸」又「判为漂移」，那是自相矛盾
        both = set(payload.get("faceMissing") or []) & set(payload.get("drifted") or [])
        if both:
            return JudgeResult("identity.consistency", False, f"同镜既未检出又判漂移：{sorted(both)[:5]}")
        # SFace 的余弦距离尺度比 HOG 宽：套用 0.32 会把「同角色换个镜头」判成漂移，
        # 白白触发重出（每镜都要花积分），所以这里给个下限提醒，不直接判失败
        if "sface" in backend and isinstance(payload.get("maxDistance"), (int, float)) \
                and float(payload["maxDistance"]) < 0.4:
            return JudgeResult("identity.threshold_scale", True,
                               f"SFace 阈值 {payload['maxDistance']} 偏小，可能把同角色跨镜头判成漂移",
                               severity="WARN")

    missing = payload.get("missing") or []
    return JudgeResult("identity.files", not missing,
                       "" if not missing else f"缺文件：{missing[:5]}")


def rule_samplecheck_present(payload: dict) -> JudgeResult:
    items = payload.get("items") or []
    return JudgeResult("samplecheck.items", bool(items),
                       "" if items else "样片检查没有条目")


def rule_compose_ok(payload: dict) -> JudgeResult:
    if int(payload.get("clipCount") or 0) <= 0:
        return JudgeResult("compose.clips", False, "合成没有输入片段")
    if not _artifact_url_ok(payload.get("url")):
        return JudgeResult("compose.url", False, "成片地址不合法")
    sec = float(payload.get("durationSec") or 0)
    if sec <= 0:
        return JudgeResult("compose.duration", False, "成片时长读不出来")

    # 字幕：声明了就的确实有东西，不许写个 "soft" 却一条都没有
    sub = payload.get("subtitles")
    if sub in ("soft", "burn", "srt-only"):
        if int(payload.get("subtitleCues") or 0) <= 0:
            return JudgeResult("compose.subtitles", False,
                               f"声明字幕方式为 {sub} 但没有任何一条字幕")
        if not payload.get("subtitlePath"):
            return JudgeResult("compose.subtitles_path", False, "字幕没有落盘路径")
        if sub in ("soft", "burn") and payload.get("subtitleError"):
            return JudgeResult("compose.subtitles_mux", False,
                               f"字幕封装报错：{str(payload['subtitleError'])[:120]}")
    return JudgeResult("compose.duration", True)


def rule_estimate_nonzero(payload: dict) -> JudgeResult:
    """预估价为 0 说明价格表没读到或上游镜头数据是空的——这是硬故障。"""
    total = int(payload.get("totalCredits") or 0)
    return JudgeResult("estimate.nonzero", total > 0,
                       "" if total > 0 else "预估价为 0，检查价格表与上游镜头数据")


def rule_reserve_within_budget(payload: dict) -> JudgeResult:
    """预算不足是「用户该做决定」的事，不是产物的错：用 WARN 提醒，不当打回理由。

    这几个环节是算出来的，打回重跑结果一模一样，BLOCK 只会让它转人工。
    """
    ok = bool(payload.get("ok"))
    remaining = int(payload.get("remaining") or 0)
    return JudgeResult("reserve.within_budget", ok,
                       "" if ok else f"预算不足：缺 {-remaining} 积分，调高上限后可继续",
                       severity="WARN")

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
    "board.assets": [rule_assets_kinds],
    "board.anchor-check": [rule_anchor_check_clean],
    "board.timing": [rule_timing_total],
    "board.judge": [rule_judge_no_fail],
    "board.props": [rule_props_present],

    "media.estimate": [rule_estimate_nonzero],
    "media.reserve": [rule_reserve_within_budget],
    "media.reconcile": [],

    # 出图 / 出片 / 后期：不挂号就会掉进阶段兜底，拿分镜规则去判视频产物
    "board.refimage": [rule_refimage_real],
    "board.firstframe": [rule_firstframe_present],
    "media.sample": [rule_clips_present],
    "media.render": [rule_clips_present],
    "media.redo": [rule_clips_present],
    "media.audio": [rule_voiceover_honest],
    "media.sample-check": [rule_samplecheck_present],
    "media.identity": [rule_identity_honest],
    "media.edit": [rule_compose_ok],
    "media.final": [rule_compose_ok],
}

# 兜底：未登记环节按阶段走。保留是为了 media 等非文本环节还能被检查。
_BASE_FALLBACK: Dict[str, List[Callable[[dict], JudgeResult]]] = {
    "market": [rule_report_sources],
    "story": [rule_outline_turns],
    "board": _SHOTS_RULES + [rule_anchor_bound],
    "media": [rule_budget_ceiling],
}

def _merge_dicts(*sources: Dict[str, List[Callable[[dict], JudgeResult]]]
                 ) -> Dict[str, List[Callable[[dict], JudgeResult]]]:
    """多个判据注册表按 key 聚合合并；同 key 内按注册顺序去重（先注册优先）。

    踩坑记录：第一版按「先骨架全部 key、再扩充全部 key」的顺序往 merged 里
    塞，扩充表对同名 key 直接整个覆盖，17 条骨架判据全被顶掉——单元测试
    只测了扩充判据所以没抓到，是自检计数对不上账才暴露的。
    """
    grouped: Dict[str, List[Callable[[dict], JudgeResult]]] = {}
    for src in sources:
        for key, funcs in src.items():
            grouped.setdefault(key, []).extend(funcs)
    merged: Dict[str, List[Callable[[dict], JudgeResult]]] = {}
    for key, funcs in grouped.items():
        seen, out = set(), []
        for f in funcs:
            rid = f({}).rule_id
            if rid not in seen:
                seen.add(rid)
                out.append(f)
        merged[key] = out
    return merged


def _merge_step_rules() -> Dict[str, List[Callable[[dict], JudgeResult]]]:
    merged = _merge_dicts(RULES_BY_STEP, EXTRA_RULES_BY_STEP)
    # 全局判据追加到每个环节尾部：有 stepKey 时不走兜底，global 必须显式追加
    for key, funcs in merged.items():
        have = {f({}).rule_id for f in funcs}
        merged[key] = funcs + [g for g in GLOBAL_RULES if g({}).rule_id not in have]
    return merged


def _merge_fallback() -> Dict[str, List[Callable[[dict], JudgeResult]]]:
    return _merge_dicts(_BASE_FALLBACK, EXTRA_FALLBACK)


RULES_BY_STEP = _merge_step_rules()
RULES = _merge_fallback()


def run_all(stage: str, payload: dict, step_key: str = "") -> List[JudgeResult]:
    funcs = RULES_BY_STEP.get(step_key) if step_key else None
    if funcs is None:
        funcs = RULES.get(stage, [])
    return [f(payload) for f in funcs]


def summarise(results: List[JudgeResult]) -> str:
    """BLOCK 未过 = 打回；WARN 未过 = 留痕放行。账分开记，混在一起没人看。"""
    if not results:
        return "无适用判据"
    block_fail = [r for r in results if not r.passed and r.severity == "BLOCK"]
    warn_fail = [r for r in results if not r.passed and r.severity == "WARN"]
    parts = [f"判据 {len(results) - len(block_fail) - len(warn_fail)}/{len(results)} 通过"]
    if block_fail:
        parts.append("打回：" + "；".join(f"{r.rule_id}: {r.message}" for r in block_fail))
    if warn_fail:
        parts.append("提醒：" + "；".join(f"{r.rule_id}: {r.message}" for r in warn_fail[:4]))
    return "；".join(parts)


def blocking_failures(results: List[JudgeResult]) -> List[JudgeResult]:
    """给执行流用：只有 BLOCK 未过才触发修订回环。"""
    return [r for r in results if not r.passed and r.severity == "BLOCK"]


def all_rule_ids() -> List[str]:
    """给自检与前端「质量规矩」页用：列出所有已落地的判据 id。

    判据函数对空 payload 都必须安全（这是写判据的约定），所以直接空跑一次取 id。
    """
    ids = set()
    for fs in list(RULES_BY_STEP.values()) + list(RULES.values()):
        for f in fs:
            ids.add(f({}).rule_id)
    return sorted(ids)


# ---- 判据元数据 ----------------------------------------------------------
# 真源就在这里，别处只做导出（`runtime.py --dump-rules` → judge_rule 表 → 管理端页面）。
# incidentRef 只写真实发生过的：写不出来的留空，不许编一个像样的「事故」来凑数。

RULE_META: Dict[str, Dict[str, str]] = {
    "shot.duration_range": {
        "scope": "SHOT", "severity": "BLOCK",
        "fixHint": "把单镜调到 3–15 秒；装不下就拆成两镜，别硬拉时长",
    },
    "shot.one_action": {
        "scope": "SHOT", "severity": "BLOCK",
        "incidentRef": "第一期按逗号切分动作，25 镜里误伤 10 镜",
        "fixHint": "分号/句号切开后的后半句删掉或拆到下一镜；逗号连的修饰保留",
    },
    "shot.camera_motivation": {
        "scope": "SHOT", "severity": "BLOCK",
        "fixHint": "补一句「为什么这个镜头要动」，或者直接改回固定",
    },
    "shot.size_variety": {
        "scope": "SHOT", "severity": "WARN",
        "fixHint": "插入一个不同景别，景别变化是竖屏唯一的剪辑节奏",
    },
    "shot.camera_ratio": {
        "scope": "SHOT", "severity": "WARN",
        "incidentRef": "接真模型后首轮，25 镜里 16 镜都在推拉摇移",
        "fixHint": "运动镜头压到三分之一以内，优先保留有明确动机的那几个",
    },
    "asset.anchor_required": {
        "scope": "ASSET", "severity": "BLOCK",
        "fixHint": "给每个角色补 @CHR-xx 锚点，下游出图靠它定位",
    },
    "asset.anchor_unique": {
        "scope": "ASSET", "severity": "BLOCK",
        "fixHint": "锚点重复会让出图串脸，重新编号",
    },
    "asset.locked_visible": {
        "scope": "ASSET", "severity": "WARN",
        "incidentRef": "字面匹配两版都被同义改写打死（左眉旧疤 / 驼背对背驼得厉害）",
        "fixHint": "把 locked 的特征原样写进 look，别只锁不写",
    },
    "script.beat_action": {
        "scope": "SCRIPT", "severity": "BLOCK",
        "fixHint": "每个节拍都要有能被拍出来的物理动作",
    },
    "script.dialogue_short": {
        "scope": "SCRIPT", "severity": "WARN",
        "fixHint": "竖屏一屏只放十几个字，长台词拆成两句或改成动作",
    },
    "story.episode_turn": {
        "scope": "EPISODE", "severity": "BLOCK",
        "fixHint": "每集补一个具体转折事件，不要写「情绪升温」",
    },
    "story.act_turning": {
        "scope": "EPISODE", "severity": "BLOCK",
        "fixHint": "每一幕都要有转折点，且要让主角失去点什么",
    },
    "story.protagonist_flaw": {
        "scope": "EPISODE", "severity": "WARN",
        "fixHint": "给主角一个会害到自己的缺陷，没有缺陷的剧情只能靠巧合推进",
    },
    "market.comparables": {
        "scope": "MARKET", "severity": "BLOCK",
        "fixHint": "至少给两个对标；只有一个说明还没摸清赛道",
    },
    "market.comparable_gap": {
        "scope": "MARKET", "severity": "WARN",
        "fixHint": "每个对标都要写清它没做到、我们能补的缺口",
    },
    "market.selling_proof": {
        "scope": "MARKET", "severity": "WARN",
        "fixHint": "卖点后面补证据：剧里的具体设计，或可查的外部依据",
    },
    "media.budget_ceiling": {
        "scope": "MEDIA", "severity": "BLOCK",
        "fixHint": "预估超预算就调低规格或调高预算，不能带病出片",
    },
}


def dump_rule_meta() -> List[Dict[str, str]]:
    """导出全部判据元数据，供控制面写 judge_rule 表。"""
    merged_meta = dict(RULE_META)
    merged_meta.update(EXTRA_RULE_META)
    out = []
    for rule_id in all_rule_ids():
        meta = merged_meta.get(rule_id, {})
        out.append({
            "ruleCode": rule_id,
            "scope": meta.get("scope", "SHOT"),
            "severity": meta.get("severity", "BLOCK"),
            "incidentRef": meta.get("incidentRef", ""),
            "fixHint": meta.get("fixHint", ""),
        })
    return out
