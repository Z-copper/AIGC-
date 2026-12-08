"""规则块装配器：按 task_type 取规则块，按预算裁剪，记装配日志。

规则块是带 YAML front-matter 的 Markdown（skills/L1/*.md），
第二期会扩到 28 块；第一期只放少量示例块，装配链路先跑通。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List


@dataclass
class SkillBlock:
    name: str
    priority: int
    body: str
    task_types: List[str] = field(default_factory=list)
    tokens: int = 0

    def __post_init__(self) -> None:
        if not self.tokens:
            self.tokens = max(1, len(self.body) // 2)


def _parse_front_matter(raw: str) -> tuple[Dict[str, object], str]:
    """极简 front-matter 解析：只认 key: value 与 key: [a, b]。不引入 pyyaml。"""
    if not raw.startswith("---"):
        return {}, raw
    end = raw.find("\n---", 3)
    if end < 0:
        return {}, raw
    head = raw[3:end].strip("\n")
    body = raw[end + 4:].lstrip("\n")
    meta: Dict[str, object] = {}
    for line in head.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if val.startswith("[") and val.endswith("]"):
            meta[key] = [p.strip().strip("'\"") for p in val[1:-1].split(",") if p.strip()]
        else:
            meta[key] = val.strip("'\"")
    return meta, body


def _find_skills_dir() -> Path:
    """向上找 skills/L1；环境变量 SKILLS_DIR 优先。"""
    env = os.environ.get("SKILLS_DIR")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "skills" / "L1"
        if candidate.is_dir():
            return candidate
    return here.parents[-1] / "skills" / "L1"


class Assembler:
    def __init__(self, skills_dir: str | os.PathLike | None = None) -> None:
        # 不写死层级：从当前文件往上找项目的 skills/L1，找不到就用仓库根默认值
        default = _find_skills_dir()
        self.skills_dir = Path(skills_dir) if skills_dir else default
        self._blocks: List[SkillBlock] | None = None

    def blocks(self) -> List[SkillBlock]:
        if self._blocks is not None:
            return self._blocks
        out: List[SkillBlock] = []
        if self.skills_dir.is_dir():
            for p in sorted(self.skills_dir.glob("*.md")):
                meta, body = _parse_front_matter(p.read_text(encoding="utf-8"))
                out.append(
                    SkillBlock(
                        name=str(meta.get("name", p.stem)),
                        priority=int(str(meta.get("priority", 50))),
                        body=body,
                        task_types=list(meta.get("task_types", [])),  # type: ignore[arg-type]
                    )
                )
        self._blocks = out
        return out

    def assemble(self, task_type: str, budget_tokens: int) -> tuple[str, List[dict]]:
        """返回 (拼好的规则文本, 装配日志)。

        取舍口径：先按 task_type 过滤，再按 priority 升序（越小越先），
        超出预算就整块丢弃并记一行 dropped，绝不做半块截断。
        """
        picked = [b for b in self.blocks() if not b.task_types or task_type in b.task_types]
        picked.sort(key=lambda b: (b.priority, b.name))

        used, text_parts, log = 0, [], []
        for b in picked:
            if used + b.tokens > budget_tokens:
                log.append({"block": b.name, "action": "dropped", "tokens": b.tokens,
                            "reason": "超出预算"})
                continue
            used += b.tokens
            text_parts.append(f"## {b.name}\n{b.body.strip()}")
            log.append({"block": b.name, "action": "kept", "tokens": b.tokens})

        return "\n\n".join(text_parts), log
