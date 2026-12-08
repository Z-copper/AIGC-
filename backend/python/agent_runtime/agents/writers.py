"""Writer / Reviser：按环节类型产出结构化草稿。

第一期 mock：结构是真的，正文是占位，绝不联网、不花钱。
第二期把 MockWriter 换成真实 Writer（LlmProvider + 提示词），产出的 payload 结构不动。
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict

from providers.llm import LlmProvider

STAGE_TITLES = {
    "market": "市场分析",
    "story": "故事开发",
    "board": "分镜资产",
    "media": "媒体生成",
}

# 真模型提示词，只覆盖纯文本两段。
# 统一要求「只输出正文」：模型爱自己加标题和编号，直接写进字段会污染判据。
_STAGE_BRIEF: Dict[str, tuple] = {
    "market": (
        "你是短剧与漫剧的市场分析师。判断要具体、可执行，不要写空话套话。",
        "选题：{topic}\n题材：{genre}\n画风：{artStyle}\n计划集数：{episodeCount}\n\n"
        "请给出 180 到 260 字的市场判断，覆盖四点：目标受众是谁、核心卖点是什么、"
        "同类题材常见的坑、可以参考的对标方向。\n"
        "只输出正文，不要标题、不要编号、不要 markdown 符号。",
    ),
    "story": (
        "你是短剧编剧，习惯把冲突前置、每集结尾留钩子。",
        "选题：{topic}\n题材：{genre}\n集数：{episodeCount}\n\n"
        "请给出 120 到 200 字的故事前提，包含三样：一句话卖点、主角当下最大的困境、"
        "全剧最大的那个反转。\n"
        "只输出正文，不要标题、不要编号、不要 markdown 符号。",
    ),
}


def canonical_fp(payload: Any) -> str:
    """规范化 JSON 指纹：键排序、无多余空白、UTF-8，sha256。与控制面口径一致。"""
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class MockWriter:
    """结构真实、内容占位。

    故意在第 0 轮留一个可被机判抓到的缺陷，用来演示「初审 → 打回 → 修订 → 通过」闭环；
    revisionNo >= 1 时修订器补上缺陷。这样第一期不接真模型也能验证整条回环。
    """

    def __init__(self, llm: LlmProvider | None = None) -> None:
        self.llm = llm or LlmProvider()

    def write(self, stage: str, task_type: str, revision_no: int, rules_text: str,
              human_comment: str, variables: Dict[str, str] | None = None) -> Dict[str, Any]:
        builder = {
            "market": self._market,
            "story": self._story,
            "board": self._board,
            "media": self._media,
        }.get(stage, self._generic)
        payload = builder(task_type, revision_no)
        # 真模型只接纯文本两段（市场、故事）。分镜/媒体要结构化输出，P2-2 拆环节时再做，
        # 现在强行让模型吐 JSON 会引入解析失败，反而看不出链路通不通。
        if self.llm.real and stage in _STAGE_BRIEF:
            payload = self._compose(stage, payload, rules_text, human_comment, variables or {})
        payload["_meta"] = {
            "stage": stage,
            "stepKey": task_type,
            "revisionNo": revision_no,
            "engine": "real" if self.llm.real else "mock",
            "rulesApplied": rules_text.count("## ") if rules_text else 0,
            "humanComment": human_comment or "",
            "llmModel": self.llm.model_for("generate") if self.llm.real else "mock",
        }
        return payload

    def _compose(self, stage: str, payload: Dict[str, Any], rules_text: str,
                 human_comment: str, variables: Dict[str, str]) -> Dict[str, Any]:
        """调真模型写正文，只替换主叙述字段，结构骨架不动（下游判据依赖结构）。"""
        system, template = _STAGE_BRIEF[stage]
        user = template.format_map(defaultdict(str, variables))
        if rules_text:
            user += "\n\n必须遵守的规矩：\n" + rules_text[:1500]
        if human_comment:
            user += "\n\n上一轮人工意见，这轮必须改到位：\n" + human_comment

        reply = self.llm.complete(system, user, max_tokens=1200, purpose="generate")
        out = dict(payload)
        out["summary" if stage == "market" else "logline"] = reply.text
        out["_llm"] = {
            "model": reply.model,
            "tokensIn": reply.tokens_in,
            "tokensOut": reply.tokens_out,
            "attempts": reply.attempts,
            "finishReason": reply.finish_reason,
        }
        return out

    def revise(self, stage: str, task_type: str, revision_no: int, draft: Dict[str, Any],
               failures: str, human_comment: str) -> Dict[str, Any]:
        """定向修订：只改被判据打回的部分，其余原样保留。"""
        fixed = dict(draft)
        fixed["_meta"] = dict(draft.get("_meta") or {})
        fixed["_meta"]["revisionNo"] = revision_no
        fixed["_meta"]["revisedFrom"] = failures
        if human_comment:
            fixed["_meta"]["humanComment"] = human_comment

        if stage == "board" and isinstance(draft.get("shots"), list):
            for s in fixed["shots"]:
                if not (3.0 <= float(s.get("durationSec") or 0) <= 15.0):
                    s["durationSec"] = 4.0
                acts = [a for a in str(s.get("action", "")).replace("；", ";").split(";") if a.strip()]
                if len(acts) > 1:
                    s["action"] = acts[0].strip()
                if s.get("cameraMove") not in (None, "", "固定") and not s.get("cameraReason"):
                    s["cameraReason"] = "跟随主角视线，交代空间关系"
        elif stage == "story" and isinstance(draft.get("episodes"), list):
            for i, e in enumerate(fixed["episodes"]):
                if not e.get("turn"):
                    e["turn"] = f"第 {i + 1} 集补入转折：人物立场反转"
        elif stage == "market" and isinstance(draft.get("comparables"), list):
            while len(fixed["comparables"]) < 2:
                fixed["comparables"].append({"title": f"对标 {chr(65 + len(fixed['comparables']))}",
                                             "why": "同画风、不同设定"})
        return fixed

    # ---- 各阶段占位结构 ----

    def _market(self, task_type: str, rev: int) -> Dict[str, Any]:
        # 第 0 轮故意少一个对标，是给 mock 演示「判据失败 → 修订 → 通过」用的。
        # 接真模型时这个缺陷没意义，会白烧一次调用，所以只在 mock 下制造。
        deficit = rev == 0 and not self.llm.real
        comparables = [{"title": "对标 A", "why": "同类题材头部"}]
        if not deficit:
            comparables.append({"title": "对标 B", "why": "同画风、不同设定"})
        return {
            "summary": f"{STAGE_TITLES['market']}·{task_type} 占位结论",
            "comparables": comparables,
            "audience": {"ageBand": "18-30", "sellingPoint": "强反转 + 高密度冲突"},
            "positioning": "竖屏 3 分钟漫剧，单集 12-16 镜",
        }

    def _story(self, task_type: str, rev: int) -> Dict[str, Any]:
        deficit = rev == 0 and not self.llm.real
        return {
            "logline": "占位一句话故事",
            "episodes": [
                {"no": 1, "title": "开局钩子", "turn": "主角身份反转"},
                {"no": 2, "title": "冲突升级", "turn": None if deficit else "反派动机揭晓"},
            ],
            "characters": [
                {"name": "主角", "anchor": "@CHR-01", "look": "黑发、风衣、右眉有疤"},
                {"name": "反派", "anchor": "@CHR-02", "look": "银发、旧西装"},
            ],
        }

    def _board(self, task_type: str, rev: int) -> Dict[str, Any]:
        """分镜资产阶段有两种产物：定妆图（人物外观）与分镜稿。"""
        if task_type == "board.refimage":
            return self._refimage(rev)
        return self._board_shots(rev)

    def _refimage(self, rev: int) -> Dict[str, Any]:
        """定妆图：每个角色正/侧/背三视图 + 外观锚点。

        mock 下图片地址是 mock:// 占位，前端据此画占位块；第二期换成真实图片地址即可。
        第 0 轮故意让反派缺背面图，用来演示「用户打回 → 重出 → 再确认」。
        """
        base = "mock://image/board.refimage"
        hero = {"FRONT": f"{base}/CHR-01/front",
                "SIDE": f"{base}/CHR-01/side",
                "BACK": f"{base}/CHR-01/back"}
        villain = {"FRONT": f"{base}/CHR-02/front",
                   "SIDE": f"{base}/CHR-02/side"}
        if rev >= 1:
            villain["BACK"] = f"{base}/CHR-02/back"
        return {
            "revisionNo": rev,
            "styleNote": "厚涂质感，冷色环境光，竖屏 9:16，单集统一画风",
            "characters": [
                {
                    "anchor": "@CHR-01",
                    "name": "林晚",
                    "role": "主角",
                    "look": "黑发齐肩、旧灰色卫衣、左手腕一道旧疤，眼神偏钝",
                    "ageBand": "20 出头",
                    "locked": ["发型", "左手腕疤痕", "卫衣款式"],
                    "views": hero,
                },
                {
                    "anchor": "@CHR-02",
                    "name": "老陈",
                    "role": "店长",
                    "look": "花白短发、深色围裙、常年戴白手套，左手小指略弯",
                    "ageBand": "50 上下",
                    "locked": ["发型", "手套", "小指弯折"],
                    "views": villain,
                },
            ],
        }

    def _board_shots(self, rev: int) -> Dict[str, Any]:
        shots = [
            {"no": 1, "size": "MEDIUM", "durationSec": 4.0, "action": "主角推门进店",
             "cameraMove": "固定", "cameraReason": "", "anchor": "@SCN-01"},
            {"no": 2, "size": "CLOSE UP", "durationSec": 2.0 if rev == 0 else 4.0,
             "action": "眼神扫过货架" if rev == 0 else "眼神扫过货架",
             "cameraMove": "推", "cameraReason": "", "anchor": "@SCN-01"},
            {"no": 3, "size": "WIDE", "durationSec": 5.0, "action": "全景交代空间",
             "cameraMove": "固定", "cameraReason": "", "anchor": "@SCN-01"},
        ]
        return {
            "episodeNo": 1,
            "shots": shots,
            "characters": [
                {"name": "主角", "anchor": "@CHR-01"},
                {"name": "反派", "anchor": "@CHR-02" if rev >= 0 else ""},
            ],
        }

    def _media(self, task_type: str, rev: int) -> Dict[str, Any]:
        return {
            "episodeNo": 1,
            "estimateCredit": 180,
            "budgetCredit": 600,
            "clips": [{"shotNo": 1, "provider": "mock", "durationSec": 4.0, "credit": 30}],
        }

    def _generic(self, task_type: str, rev: int) -> Dict[str, Any]:
        return {"summary": f"{task_type} 占位产物", "revisionNo": rev}


def write_artifact(out_dir: Path, run_no: str, step_key: str, revision_no: int,
                   payload: Dict[str, Any]) -> Path:
    """产物落文件，不落库：Python 侧不抢 SQLite 写锁，库里只存引用。"""
    target = out_dir / run_no
    target.mkdir(parents=True, exist_ok=True)
    path = target / f"{step_key}.r{revision_no}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
