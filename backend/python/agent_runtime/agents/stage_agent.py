"""分环节 Agent：一份提示词文件 + 一份输出契约 = 一个环节。

循环只有一条：读提示词 → 渲染变量 → 调模型 → 抠 JSON → Pydantic 校验。
不在这里写任何环节专属的 if/else。要改某个环节的行为，改它那份 .md，不改这段代码。

失败处理分三层，越往下越少见：
  1. 模型输出夹了 ```json 围栏或前后废话 → `_extract_json` 兜掉，重试机会都不用花。
  2. 校验不过 → 把 Pydantic 的逐条错误喂回模型改一次（temperature 降到 0.2）。
  3. 还不过 → 抛 ContractViolation，由 writer 决定降级，绝不假装成功。
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Type

from pydantic import BaseModel, ValidationError

from agents.contracts import CONTRACTS, contract_by_name
from common.frontmatter import parse_front_matter
from providers.llm import LlmError, LlmProvider

_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.S)


class PromptNotFound(FileNotFoundError):
    """提示词文件缺失。这属于部署问题，不该静默降级成 mock。"""


class ContractViolation(RuntimeError):
    """模型产出不合契约，且修复一次后仍不合。"""

    def __init__(self, step_key: str, errors: List[str], raw: str) -> None:
        super().__init__(f"{step_key} 输出不合契约：" + "；".join(errors[:5]))
        self.step_key = step_key
        self.errors = errors
        self.raw = raw


@dataclass
class PromptSpec:
    """一份提示词文件的全部信息。front-matter 是配置，正文是 system prompt。"""

    step: str
    label: str
    stage: str
    body: str
    contract_name: str
    model_purpose: str = "generate"
    temperature: float = 0.7
    max_tokens: int = 1400
    inputs: List[str] = field(default_factory=list)
    depends: List[str] = field(default_factory=list)
    rules_blocks: List[str] = field(default_factory=list)
    version: int = 1
    path: str = ""

    @property
    def contract(self) -> Type[BaseModel]:
        model = contract_by_name(self.contract_name)
        if model is None:
            raise ContractViolation(self.step, [f"未注册的输出契约 {self.contract_name}"], "")
        return model


def default_prompts_dir() -> Path:
    env = os.environ.get("PROMPTS_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent / "prompts"


class PromptLibrary:
    """按 stepKey 装载提示词，带缓存——同一环节一集里会被调用很多次。"""

    def __init__(self, prompts_dir: str | os.PathLike | None = None) -> None:
        self.dir = Path(prompts_dir) if prompts_dir else default_prompts_dir()
        self._cache: Dict[str, PromptSpec] = {}

    def load(self, step_key: str) -> PromptSpec:
        if step_key in self._cache:
            return self._cache[step_key]
        path = self.dir / f"{step_key}.md"
        if not path.is_file():
            raise PromptNotFound(f"提示词文件不存在：{path}")
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        spec = PromptSpec(
            step=str(meta.get("step", step_key)),
            label=str(meta.get("label", step_key)),
            stage=str(meta.get("stage", step_key.split(".")[0])),
            body=body.strip(),
            contract_name=str(meta.get("contract", "")),
            model_purpose=str(meta.get("model_purpose", "generate")),
            temperature=float(str(meta.get("temperature", 0.7))),
            max_tokens=int(str(meta.get("max_tokens", 1400))),
            inputs=list(meta.get("inputs", [])),          # type: ignore[arg-type]
            depends=list(meta.get("depends", [])),        # type: ignore[arg-type]
            rules_blocks=list(meta.get("rules_blocks", [])),  # type: ignore[arg-type]
            version=int(str(meta.get("version", 1))),
            path=str(path),
        )
        if spec.step != step_key:
            raise ValueError(f"{path.name} 的 step 是 {spec.step}，与文件名对不上")
        if not spec.contract_name:
            raise ValueError(f"{path.name} 缺 contract 字段")
        self._cache[step_key] = spec
        return spec

    def steps(self) -> List[str]:
        return sorted(p.stem for p in self.dir.glob("*.md"))


def _extract_json(text: str) -> str:
    """从模型回复里抠出**第一个完整的** JSON 对象。

    模型有三种不老实的方式，都得就地兜掉，不该花重试：
      1. 包一层 ```json 围栏；
      2. 先说两句再给 JSON（「好的，下面是结果：」）；
      3. **连续吐两个 JSON 对象**——这个最坑：从第一个 `{` 切到最后一个 `}`
         会把两段拼在一起，报「Extra data」。story.world 实测踩过。

    所以用 raw_decode 只认第一个对象，后面有多少都扔掉。
    """
    text = text.strip()
    fence = _FENCE.search(text)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    if start < 0:
        return text
    candidate = text[start:]
    try:
        obj, _ = json.JSONDecoder().raw_decode(candidate)
        return json.dumps(obj, ensure_ascii=False)
    except json.JSONDecodeError:
        # 截断的 JSON 走这里：切到最后一个 } 交给上层报错，由预算加倍那层去救。
        end = candidate.rfind("}")
        return candidate[:end + 1] if end > 0 else candidate


def _format_errors(err: ValidationError) -> List[str]:
    """把 Pydantic 的错误压成一行一条，喂回模型时它读得懂。"""
    out = []
    for e in err.errors():
        loc = ".".join(str(x) for x in e["loc"]) or "(root)"
        out.append(f"{loc}: {e['msg']}")
    return out


def _strip_titles(node: Any) -> None:
    """递归去掉 schema 里的 title 字段。

    Pydantic 会给每个模型、每个字段都生成 title（就是中文类名/字段名），
    塞进提示词纯属浪费 token，还容易让模型以为要输出这个 title。
    """
    if isinstance(node, dict):
        node.pop("title", None)
        for v in node.values():
            _strip_titles(v)
    elif isinstance(node, list):
        for v in node:
            _strip_titles(v)


def schema_hint(model: Type[BaseModel]) -> str:
    """把输出契约渲染成提示词里的一段 JSON Schema。

    这一步是整个方案的关键。契约写在代码里，模型看不见——不把字段名告诉它，
    它就会输出 `matches`（而非 `comparables`）、给每条加个 `note` 字段。
    实测不注入 schema 时契约违规率高达四成，注入后基本归零。

    所以字段名只在一处定义（contracts.py），提示词文件里不重复写，
    改契约就自动同步，不会出现「提示词说过时字段名」这种漂移。
    """
    schema = model.model_json_schema()
    _strip_titles(schema)
    return (
        "## 输出字段契约\n"
        "必须严格使用下列字段名与类型。不改名、不加字段、不嵌套多余层级。\n"
        "标 required 的必须出现；标 enum 的只能从给定值里选。\n"
        "```json\n"
        + json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
        + "\n```"
    )


class StageAgent:
    """一个环节的执行体。所有环节共用，行为差异全在提示词与契约里。"""

    def __init__(self, llm: LlmProvider, library: PromptLibrary | None = None) -> None:
        self.llm = llm
        self.library = library or PromptLibrary()

    def supports(self, step_key: str) -> bool:
        return step_key in CONTRACTS and (self.library.dir / f"{step_key}.md").is_file()

    def run(self, step_key: str, variables: Dict[str, str], rules_text: str = "",
            human_comment: str = "", extra_context: str = "") -> Dict[str, Any]:
        spec = self.library.load(step_key)
        user = self._render(spec, variables, rules_text, human_comment, extra_context)

        reply = self._complete(spec, spec.body, user, spec.max_tokens, spec.temperature)
        payload, errors = self._validate(spec, reply.text)
        if payload is not None:
            payload["_llm"] = self._llm_meta(reply, spec, attempts=1)
            return payload

        # 第二轮：把错误原样喂回去。降温度是为了让它照着改，不是重新发挥。
        repair_user = (
            user
            + "\n\n你上一次的输出不符合要求，问题如下：\n"
            + "\n".join(f"- {e}" for e in errors[:8])
            + "\n\n请只输出修正后的 JSON，字段必须与要求完全一致，不要额外字段，不要解释。"
        )
        retry = self._complete(spec, spec.body, repair_user, spec.max_tokens, 0.2)
        payload, errors2 = self._validate(spec, retry.text)
        if payload is not None:
            payload["_llm"] = self._llm_meta(retry, spec, attempts=2)
            payload["_llm"]["repaired"] = True
            payload["_llm"]["firstErrors"] = errors[:8]
            return payload

        raise ContractViolation(step_key, errors2, retry.text[:1000])

    # ---- 内部 ----

    def _complete(self, spec: PromptSpec, system: str, user: str,
                  max_tokens: int, temperature: float):
        """调模型，并对「预算不够」做一次自动加倍。

        deepseek-v4-flash 先思考再作答，思考长度不可控，输出预算不足有两种表现：
          - 正文全空、finish_reason=length（思考吃光了）；
          - 正文写到一半被砍断，返回的是残缺 JSON。
        第二种更阴——它不抛错，等到 json.loads 才炸，报出来的是一条「不是合法 JSON」，
        看着像模型不会写 JSON，其实是钱没给够。实测 story.props / market.report
        两个环节都是这么挂的，加倍后一次过。

        只加倍一次，不循环：再不够就是提示词要缩内容，不是继续加钱。
        """
        def call(budget: int):
            return self.llm.complete(system, user, max_tokens=budget,
                                     purpose=spec.model_purpose,
                                     temperature=temperature, json_mode=True)

        try:
            reply = call(max_tokens)
        except LlmError as e:
            if e.kind != "EMPTY_CONTENT":
                raise
            reply = call(max_tokens * 2)
            reply.attempts = max(reply.attempts, 2)
            reply.budget_doubled = True
            return reply

        if reply.finish_reason == "length":
            reply = call(max_tokens * 2)
            reply.attempts = max(reply.attempts, 2)
            reply.budget_doubled = True
        return reply

    def _render(self, spec: PromptSpec, variables: Dict[str, str], rules_text: str,
                human_comment: str, extra_context: str) -> str:
        def fill(text: str) -> str:
            # 用 str.format_map 的宽容版：缺变量填空串，不抛 KeyError。
            # 缺变量是控制面没传，应当由判据去判，而不是在这里崩掉整条链。
            class _Soft(dict):
                def __missing__(self, k: str) -> str:
                    return ""
            try:
                return text.format_map(_Soft(variables))
            except (ValueError, IndexError):
                return text  # 正文里有裸花括号时原样返回，不因为格式串语法把环节弄挂

        parts = [fill(spec.body)]
        if extra_context:
            parts.append("## 上游产物\n" + extra_context)
        if rules_text:
            parts.append("## 必须遵守的规矩\n" + rules_text)
        if human_comment:
            parts.append("## 人工意见（这轮必须改到位）\n" + human_comment)
        parts.append(schema_hint(spec.contract))
        parts.append("## 输出要求\n只输出一个 JSON 对象，不要 markdown 围栏，不要任何解释文字。")
        return "\n\n".join(parts)

    def _validate(self, spec: PromptSpec, text: str):
        body = _extract_json(text)
        try:
            raw = json.loads(body)
        except json.JSONDecodeError as e:
            return None, [f"不是合法 JSON（{e.msg}，位置 {e.pos}）"]
        if not isinstance(raw, dict):
            return None, ["顶层必须是 JSON 对象"]
        try:
            model = spec.contract.model_validate(raw)
        except ValidationError as e:
            return None, _format_errors(e)
        return model.model_dump(mode="json"), []

    @staticmethod
    def _llm_meta(reply, spec: PromptSpec, attempts: int) -> Dict[str, Any]:
        return {
            "step": spec.step,
            "promptVersion": spec.version,
            "contract": spec.contract_name,
            "model": reply.model,
            "tokensIn": reply.tokens_in,
            "tokensOut": reply.tokens_out,
            "finishReason": reply.finish_reason,
            "attempts": attempts,
            "budgetDoubled": bool(getattr(reply, "budget_doubled", False)),
        }
