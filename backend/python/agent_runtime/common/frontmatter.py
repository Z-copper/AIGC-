"""YAML front-matter 解析（极简实现，不引 pyyaml）。

规则块（skills/L1/*.md）与提示词（prompts/*.md）共用同一套头部格式，
解析口径必须只有一处，否则两边对不上会变成难查的「配置不生效」。
"""

from __future__ import annotations

from typing import Dict


def parse_front_matter(raw: str) -> tuple[Dict[str, object], str]:
    """拆出头部与正文。

    只认三种值写法：纯量 `key: value`、行内列表 `key: [a, b]`、布尔 `key: true`。
    故意不支持嵌套——一旦需要嵌套，说明该换 pyyaml 了，而不是继续在正则里打补丁。
    """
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
        elif val.lower() in ("true", "false"):
            meta[key] = val.lower() == "true"
        else:
            meta[key] = val.strip("'\"")
    return meta, body
