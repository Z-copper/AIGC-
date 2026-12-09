"""确定性环节：不调模型，按上游产物算出来。

为什么单独拎出来：
    BOARD 阶段有五个环节本质是数据处理——登记资产、锚点校验、时长排布、
    判据检查、道具账本。没有一句话需要模型写。
    以前它们没有实现，落到 MockWriter 的通用占位：不管问哪个环节，一律返回
    分镜镜头数组。产物结构完全不对，下游读不懂，用户看到的也是错的数据。

数据从哪来：
    out_dir/run_no/           本运行里本阶段前面的产物（如 assets → anchor-check）
    out_dir/upstream_run_no/  上游阶段的产物（角色/场景/道具都在 STORY 那次运行里），
                              上游运行号由控制面通过 variables.upstreamRunNo 带下来。

失败策略：
    上游缺失就抛 MissingUpstream，让环节明确失败并带上原因，
    而不是安静地返回一份占位数据假装做完了。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Optional

STEPS = {
    "board.assets",
    "board.anchor-check",
    "board.timing",
    "board.judge",
    "board.props",
}

_ANCHOR_RE = re.compile(r"@(CHR|SCN|PRP)-\d{2}")
_REV_RE = re.compile(r"\.r(\d+)\.json$")


class MissingUpstream(RuntimeError):
    """上游产物缺失：这个环节没法凭自己的输入算出来。"""


def _latest(out_dir: Path, run_no: str, step_key: str) -> Optional[Dict[str, Any]]:
    """取某环节 revision 最大的产物。"""
    if not out_dir or not run_no:
        return None
    d = Path(out_dir) / run_no
    if not d.is_dir():
        return None
    best: Optional[tuple[int, Path]] = None
    pat = re.compile(re.escape(step_key) + r"\.r(\d+)\.json$")
    for p in d.iterdir():
        m = pat.match(p.name)
        if not m:
            continue
        rev = int(m.group(1))
        if best is None or rev > best[0]:
            best = (rev, p)
    if best is None:
        return None
    try:
        return json.loads(best[1].read_text(encoding="utf-8"))
    except Exception:
        return None


def _take(out_dir: Path, run_no: str, upstream_run_no: str, step_key: str) -> Optional[Dict[str, Any]]:
    """先找本运行，再找上游运行。"""
    got = _latest(out_dir, run_no, step_key)
    if got is not None:
        return got
    if upstream_run_no:
        return _latest(out_dir, upstream_run_no, step_key)
    return None


def _clip(text: Any, limit: int) -> str:
    s = str(text or "").strip().replace("\n", " ")
    return s[:limit]


# ------------------------------------------------------------------ 各环节


def board_assets(out_dir: Path, run_no: str, upstream: str, variables: Dict[str, str]) -> Dict[str, Any]:
    """把 STORY 的角色/场景/道具汇总成一张资产登记表。"""
    chars = _take(out_dir, run_no, upstream, "story.characters") or {}
    world = _take(out_dir, run_no, upstream, "story.world") or {}
    props = _take(out_dir, run_no, upstream, "story.props") or {}

    assets = []
    for c in chars.get("characters", []):
        anchor = _clip(c.get("anchor"), 24)
        if not anchor:
            continue
        note = _clip(c.get("role"), 20)
        if c.get("want"):
            note = f"{note}；{_clip(c['want'], 50)}" if note else _clip(c["want"], 70)
        assets.append({"anchor": anchor, "kind": "角色", "name": _clip(c.get("name"), 20), "note": note[:80]})

    for s in world.get("scenes", []):
        anchor = _clip(s.get("anchor"), 24)
        if not anchor:
            continue
        note = f"{_clip(s.get('timeOfDay'), 12)}：{_clip(s.get('description'), 60)}"[:80]
        assets.append({"anchor": anchor, "kind": "场景", "name": _clip(s.get("name"), 20), "note": note})

    for p in props.get("props", []):
        anchor = _clip(p.get("anchor"), 24)
        if not anchor:
            continue
        assets.append({"anchor": anchor, "kind": "道具", "name": _clip(p.get("name"), 20),
                       "note": _clip(p.get("storyFunction"), 80)})

    if not assets:
        raise MissingUpstream(
            "找不到上游故事阶段的角色/场景/道具产物（角色、世界观、道具清单至少要有一个），"
            "先把「故事开发」跑完并且通过，再回来登记资产"
        )

    try:
        episode_count = int(variables.get("episodeCount") or 1)
    except (TypeError, ValueError):
        episode_count = 1
    return {"episodeCount": max(1, episode_count), "assets": assets[:60]}


def board_anchor_check(out_dir: Path, run_no: str, upstream: str, variables: Dict[str, str]) -> Dict[str, Any]:
    """校验刚登记的资产：格式对不对、有没有重复。"""
    assets = _latest(out_dir, run_no, "board.assets")
    if not assets:
        raise MissingUpstream("资产登记表还没生成，锚点校验没有输入")
    entries = assets.get("assets", [])
    issues = []
    seen = set()
    for e in entries:
        anchor = _clip(e.get("anchor"), 24)
        if not _ANCHOR_RE.fullmatch(anchor):
            issues.append({"anchor": anchor or "(空)", "problem": "锚点格式不对，应为 @CHR-01 / @SCN-01 / @PRP-01"})
            continue
        if anchor in seen:
            issues.append({"anchor": anchor, "problem": "锚点重复：同一个编号被两个资产占用"})
            continue
        seen.add(anchor)
    total = len(entries)
    ok = max(0, total - len(issues))
    return {"total": total, "ok": ok, "issues": issues[:20]}


def _storyboard(out_dir: Path, run_no: str) -> Dict[str, Any]:
    got = _latest(out_dir, run_no, "board.storyboard")
    if not got:
        raise MissingUpstream("分镜稿还没生成，时长排布没有输入")
    return got


def board_timing(out_dir: Path, run_no: str, upstream: str, variables: Dict[str, str]) -> Dict[str, Any]:
    """按分镜顺序累加起止秒数，顺手把不合规的时长记成警告。"""
    sb = _storyboard(out_dir, run_no)
    shots = sb.get("shots", [])
    if not shots:
        raise MissingUpstream("分镜稿里一个镜头都没有，排不出时长")

    cursor = 0.0
    out = []
    warnings = []
    for s in shots:
        try:
            d = float(s.get("durationSec") or 0)
        except (TypeError, ValueError):
            d = 0.0
        if d < 3.0:
            warnings.append(f"第 {s.get('no')} 镜 {d:g}s 短于 3 秒下限")
        if d > 15.0:
            warnings.append(f"第 {s.get('no')} 镜 {d:g}s 超过 15 秒上限")
        out.append({"no": int(s.get("no") or len(out) + 1),
                    "startSec": round(cursor, 1),
                    "endSec": round(cursor + d, 1),
                    "durationSec": round(d, 1)})
        cursor += d
    return {"totalSec": round(cursor, 1), "shotCount": len(out), "shots": out[:99], "warnings": warnings[:10]}


def board_judge(out_dir: Path, run_no: str, upstream: str, variables: Dict[str, str]) -> Dict[str, Any]:
    """分镜的机判清单：镜数、时长区间、运镜动机、锚点有效性。"""
    sb = _storyboard(out_dir, run_no)
    shots = sb.get("shots", [])
    assets = _latest(out_dir, run_no, "board.assets") or {}
    anchors = {_clip(a.get("anchor"), 24) for a in assets.get("assets", [])}

    items = []

    def add(rule: str, ok: bool, message: str = "") -> None:
        items.append({"rule": rule, "passed": bool(ok), "message": message[:120]})

    add("镜数在 8-20 之间", 8 <= len(shots) <= 20, f"当前 {len(shots)} 镜")

    bad_dur = [s.get("no") for s in shots
               if not (3.0 <= float(s.get("durationSec") or 0) <= 15.0)]
    add("单镜时长 3-15 秒", not bad_dur, f"越界镜头：{bad_dur[:5]}" if bad_dur else "")

    no_reason = [s.get("no") for s in shots
                 if s.get("cameraMove") not in (None, "", "固定") and not (s.get("cameraReason") or "").strip()]
    add("非固定运镜必须写动机", not no_reason, f"缺动机镜头：{no_reason[:5]}" if no_reason else "")

    missing = [s.get("no") for s in shots if _clip(s.get("anchor"), 24) not in anchors]
    add("镜头锚点都在资产登记表里", not missing, f"找不到的锚点镜头：{missing[:5]}" if missing else "")

    passed = sum(1 for i in items if i["passed"])
    failed = len(items) - passed
    return {"passed": passed, "failed": failed, "items": items[:40]}


def board_props(out_dir: Path, run_no: str, upstream: str, variables: Dict[str, str]) -> Dict[str, Any]:
    """道具三态账本：清单里有、戏里用没用。

    判定「用没用」不能只看分镜的 action——分镜写的是动作，很少点名道具。
    剧本的 beats（动作+台词）才是道具真正被用到的位置，所以两处文本一起找。
    """
    props = _take(out_dir, run_no, upstream, "story.props") or {}
    source = props.get("props", [])
    if not source:
        raise MissingUpstream("上游没有道具清单（story.props），道具账本没有输入")

    sb = _latest(out_dir, run_no, "board.storyboard") or {}
    script = _take(out_dir, run_no, upstream, "story.script") or {}

    pieces = [f"{s.get('action', '')} {s.get('dialogue', '')}" for s in sb.get("shots", [])]
    for scene in script.get("scenes", []):
        for beat in scene.get("beats", []):
            pieces.append(f"{beat.get('action', '')} {beat.get('dialogue', '')}")
    used_text = " ".join(pieces)

    out = []
    for p in source:
        name = _clip(p.get("name"), 20)
        appears = p.get("appearsInEpisodes") or []
        used = bool(name) and name in used_text
        out.append({
            "anchor": _clip(p.get("anchor"), 24),
            "name": name,
            "appearsIn": [int(x) for x in appears][:40],
            "state": "已使用" if used else "已登记",
        })
    return {"props": out[:30]}


_BUILDERS = {
    "board.assets": board_assets,
    "board.anchor-check": board_anchor_check,
    "board.timing": board_timing,
    "board.judge": board_judge,
    "board.props": board_props,
}


def build(step_key: str, out_dir, run_no: str, upstream_run_no: str = "",
          variables: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """算一个确定性环节的产物。上游缺失抛 MissingUpstream。"""
    fn = _BUILDERS.get(step_key)
    if fn is None:
        raise KeyError(f"{step_key} 不是确定性环节")
    payload = fn(Path(out_dir), run_no, upstream_run_no, variables or {})

    # 契约自己把关：字段写错就地炸掉，别留给下游读不懂。
    # 放在这里而不是外层，是因为外层要往产物里塞 _meta（契约 extra=forbid 会拒）。
    from agents.contracts import DETERMINISTIC_CONTRACTS
    model = DETERMINISTIC_CONTRACTS.get(step_key)
    if model is not None:
        model.model_validate(payload)
    return payload
