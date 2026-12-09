"""剧本语义评审（P2-3）。

机判（judges/rules.py）只能抓结构性问题：缺字段、超长度、锚点重复。
抓不了「转折是不是真的转折」「台词像不像人话」「人设前后打脸」——
这些需要读内容本身，也就是语义评审。

设计上的三条底线：
1. **只评审文本环节**。分镜、市场报表的核心问题机判已经覆盖，
   语义评审进去只会稀释注意力、多花钱。
2. **评审失败不阻塞**。模型超时、JSON 解析不动、余额不足——一律返回 None
   跳过本环节评审，绝不能让「评审器挂了」把整个运行变成失败。
   评审器是质检员，不是生产线。
3. **fail 才打回，warn 放行**。语义判断天然有主观性，warn 打回会把
   修订回环变成抽卡。只有明确 fail（逻辑断裂、人设矛盾）才进回环。
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

from pydantic import BaseModel, ConfigDict, Field

# 参与语义评审的环节。分镜靠机判与规格引擎，市场报表靠结构判据。
SEMANTIC_STEPS = {
    "story.premise": ("立意", "logline 是否有钩子、主角缺陷是否真的会推动剧情、商业卖点是否成立"),
    "story.outline": ("三幕大纲", "幕与幕之间是否递进、转折点是否真的改变局面、结局是否回收伏笔"),
    "story.episodes": ("分集大纲", "每集是否有独立钩子与转折、集与集之间是否推进主线、是否存在注水集"),
    "story.script": ("剧本", "台词是否像人话、节拍动作是否可拍、场景转换是否有因果、人物言行是否符合人设"),
    "story.characters": ("人物小传", "want/wound/flaw 三者是否互为因果、外貌描写是否服务于人设"),
}

REVIEW_SYSTEM = """你是短剧剧本的语义评审员。你只评审内容质量，不评审格式——格式已由机器判据覆盖。

评审维度：逻辑因果（事件之间有没有真实因果）、人物一致性（言行与人设是否矛盾）、
钩子强度（观众三秒内会不会划走）、台词自然度（像不像中国人说的话）。

评分口径：
- 90-100 可以直接进制作；
- 75-89 有瑕疵但不致命，warn；
- 60-74 有明确问题，fail 打回；
- 60 以下结构性残缺，fail 打回。

你必须严格按给定 JSON 结构输出，不要输出任何结构之外的字段。"""

REVIEW_USER_TMPL = """请评审以下「{label}」环节产物。

评审重点：{focus}

产物 JSON：
```json
{payload}
```

输出 JSON：
{{
  "verdict": "pass|warn|fail",
  "score": 0-100 整数,
  "problems": [
    {{"aspect": "逻辑|人物|钩子|台词|节奏", "quote": "引用原文短句", "issue": "问题是什么", "suggestion": "怎么改"}}
  ],
  "summary": "一句话总评，不超过 60 字"
}}

problems 最多 5 条，只写真正重要的问题；没有问题就给空数组。"""


class SemanticProblem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aspect: str = Field(min_length=1, max_length=10)
    quote: str = Field(max_length=120)
    issue: str = Field(min_length=2, max_length=200)
    suggestion: str = Field(min_length=2, max_length=200)


class SemanticReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: str = Field(pattern="^(pass|warn|fail)$")
    score: int = Field(ge=0, le=100)
    problems: List[SemanticProblem] = Field(max_length=5)
    summary: str = Field(min_length=2, max_length=120)


def _trim_payload(payload: dict, limit: int = 4000) -> str:
    """payload 可能很大（整集剧本），评审前裁到预算内。保留结构、截断长文本。"""
    try:
        text = json.dumps(payload, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        text = str(payload)
    if len(text) <= limit:
        return text
    return text[:limit] + "…（截断）"


def _extract_json(text: str) -> Optional[dict]:
    """从模型输出里抠出第一个 JSON 对象。容忍 ```json 围栏与前后寒暄。"""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start = text.find("{")
    if start < 0:
        return None
    decoder = json.JSONDecoder()
    try:
        obj, _ = decoder.raw_decode(text[start:])
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def review_payload(step_key: str, payload: dict, llm) -> Optional[Dict[str, Any]]:
    """对单个环节产物做语义评审。返回评审 dict（含 _semantic 前缀字段）或 None。

    None 的含义是「本次没评审成」——不是通过，是跳过。调用方要区分：
    跳过不进 review_note 打回逻辑，但要在摘要里留一句，账要记得清楚。
    """
    if step_key not in SEMANTIC_STEPS:
        return None
    if not getattr(llm, "real", False):
        return None
    label, focus = SEMANTIC_STEPS[step_key]
    user = REVIEW_USER_TMPL.format(label=label, focus=focus, payload=_trim_payload(payload))
    # deepseek 思考过程会先吃一截预算：首跑 2048，被思考吃空（EMPTY_CONTENT/length）
    # 就加倍到 4096 再试一次——与 stage_agent 的预算加倍同纪律。
    reply = None
    for budget in (2048, 4096):
        try:
            reply = llm.complete(REVIEW_SYSTEM, user, max_tokens=budget,
                                 purpose="judge", temperature=0.3, json_mode=True)
            break
        except Exception as e:
            log.warning("语义评审 %s 调用失败（预算 %s）：%s: %s", step_key, budget, type(e).__name__, e)
            reply = None
    if reply is None:
        # 评审器自身的失败（网络/余额/超时）不阻塞生产链路
        return None
    raw = _extract_json(reply.text)
    if raw is None:
        log.warning("语义评审 %s 返回的不是 JSON，前 200 字：%s", step_key, (reply.text or "")[:200])
        return None
    try:
        review = SemanticReview.model_validate(raw)
    except Exception as e:
        log.warning("语义评审 %s 结果不合结构：%s", step_key, e)
        return None
    return {
        "verdict": review.verdict,
        "score": review.score,
        "summary": review.summary,
        "problems": [p.model_dump() for p in review.problems],
        "tokensOut": reply.tokens_out,
    }


def render_review_note(review: Optional[dict], mechanical_ok: bool, step_key: str = "") -> str:
    """把语义评审结果渲染成 review_note。约定：含「不通过」三个字就会触发打回。"""
    if not mechanical_ok:
        return "机判未通过"  # 不会走到这，防御性兜底
    if review is None:
        # 不参与语义评审的环节（结构类/清单类，如 story.props）别提评审：
        # 写「本轮未执行」会让人以为评审坏了，其实这个环节本来就不该评审。
        if step_key and step_key not in SEMANTIC_STEPS:
            return "复核通过（机判全过）"
        # 该评审却没跑成：跳过不阻塞生产，但要说清是跳过，不是通过。
        return "复核通过（机判全过；语义评审本轮跳过——评审器调用失败，详见服务日志）"
    head = f"语义评审 {review['score']} 分（{review['verdict']}）：{review['summary']}"
    if review["verdict"] == "fail":
        problems = "；".join(
            f"[{p['aspect']}] {p['issue']}（改：{p['suggestion']}）"
            for p in review["problems"][:3]
        )
        return f"语义评审不通过：{head}；问题：{problems}"
    if review["verdict"] == "warn":
        warns = "；".join(p["issue"] for p in review["problems"][:2])
        return f"复核通过（带警告）。{head}" + (f"；留意：{warns}" if warns else "")
    return f"复核通过。{head}"
