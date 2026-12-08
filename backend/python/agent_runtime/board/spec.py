from __future__ import annotations

import re
from typing import Dict, List, Tuple

"""分镜规格引擎（P2-4）。

判据负责「判」，规格引擎负责「修」：writer 产出的分镜在进判据之前，
先按竖屏短剧的物理规格把可机械修复的违规自动修掉，修过的记进
`_specFixes`（留痕，控制面能展示「这个镜头为什么被改了」）。

为什么放在 judge 之前而不是之后：
  - 修订回环每次都要花一轮模型调用，能不花就不花；
  - 规格修复是确定性的（夹紧、改固定、删后半句），不需要模型参与；
  - 判据只该抓「规格引擎修不了的」——跨镜头的节奏问题、缺锚点这类。

每条修复都遵守同一约定：**宁可少修，不可修坏**。拿不准的不动，
留给判据去判、判不过走修订回环。
"""

from agents.lexicon import CameraMove, ShotSize, allowed

MIN_SHOT_SEC, MAX_SHOT_SEC = 3.0, 15.0
MAX_SAME_SIZE_RUN = 3
MOVING_CAMERA_BUDGET = 0.34  # 运动镜头占比上限，与 judges.rules 口径一致

# 竖屏短剧每集总时长目标（秒）。低于 60s 观众没看够就划走，高于 240s 完播率崩。
TOTAL_MIN_SEC, TOTAL_MAX_SEC = 60.0, 240.0

_ANCHOR_RE = re.compile(r"^@[A-Z]{3}-\d{2}$")

# 景别词表以 lexicon 为唯一真源（9 个英文值）。同系成员可互相替换打断连跑。
VALID_SIZES = set(allowed(ShotSize))

# 景别分族：同族内的替换不改变叙事信息量，打断同景别连跑时优先在同族里换。
SIZE_FAMILY: Dict[str, str] = {
    "EXTREME CLOSE UP": "特写系", "CLOSE UP": "特写系", "MEDIUM CLOSE UP": "特写系",
    "MEDIUM": "中景系", "MEDIUM FULL": "中景系",
    "FULL": "远景系", "WIDE": "远景系", "EXTREME WIDE": "远景系",
    "OVER SHOULDER": "过肩",
}
_FAMILY_MEMBERS: Dict[str, List[str]] = {}
for _size, _fam in SIZE_FAMILY.items():
    _FAMILY_MEMBERS.setdefault(_fam, []).append(_size)

_CLOSE_FAMILY = {"特写系", "中景系"}   # 竖屏近焦系：特写+中景
_WIDE_FAMILY = {"远景系"}              # 远景系：开场信息镜可以，钩子镜不行

# 运镜词表以 lexicon 为真源：不在这个表里的值不算运动镜头
MOVING_MOVES = {m for m in allowed(CameraMove) if m != "固定"}


def _clauses(action: str) -> List[str]:
    raw = str(action).replace("；", ";").replace("。", ";")
    return [a for a in raw.split(";") if a.strip()]


def fix_duration(shots: List[dict], fixes: List[str]) -> None:
    for s in shots:
        try:
            d = float(s.get("durationSec") or 0)
        except (TypeError, ValueError):
            d = 0.0
        if d < MIN_SHOT_SEC:
            fixes.append(f"#{s.get('no')} 时长 {d}s < {MIN_SHOT_SEC}s，夹紧到 {MIN_SHOT_SEC}s")
            s["durationSec"] = MIN_SHOT_SEC
        elif d > MAX_SHOT_SEC:
            fixes.append(f"#{s.get('no')} 时长 {d}s > {MAX_SHOT_SEC}s，夹紧到 {MAX_SHOT_SEC}s")
            s["durationSec"] = MAX_SHOT_SEC


def fix_one_action(shots: List[dict], fixes: List[str]) -> None:
    for s in shots:
        parts = _clauses(str(s.get("action") or ""))
        if len(parts) > 1:
            fixes.append(f"#{s.get('no')} 一镜多动作，保留首句删 {len(parts) - 1} 句")
            s["action"] = parts[0].strip()


def fix_camera_motivation(shots: List[dict], fixes: List[str]) -> None:
    """运动镜头缺动机：直接改回固定。编一个动机比不写更危险——那是假理由。"""
    for s in shots:
        moving = str(s.get("cameraMove") or "").strip() in MOVING_MOVES
        if moving and not str(s.get("cameraReason") or "").strip():
            fixes.append(f"#{s.get('no')} 运镜缺动机，改回固定")
            s["cameraMove"] = "固定"
            s["cameraReason"] = ""


def fix_size_run(shots: List[dict], fixes: List[str]) -> None:
    """连续同景别到上限时打断。优先在同族内换（信息量不变），同族只有一个成员才跨族。"""
    for i in range(MAX_SAME_SIZE_RUN - 1, len(shots)):
        window = shots[i - MAX_SAME_SIZE_RUN + 1: i + 1]
        sizes = [str(w.get("size", "")) for w in window]
        if len(set(sizes)) != 1:
            continue
        cur = sizes[0]
        if cur not in SIZE_FAMILY:
            continue
        fam = SIZE_FAMILY[cur]
        members = [m for m in _FAMILY_MEMBERS.get(fam, []) if m != cur]
        new = members[i % len(members)] if members else ("MEDIUM" if cur != "MEDIUM" else "MEDIUM FULL")
        fixes.append(f"#{shots[i].get('no')} 连续 {MAX_SAME_SIZE_RUN} 镜 {cur}，换 {new}")
        shots[i]["size"] = new


def fix_camera_ratio(shots: List[dict], fixes: List[str]) -> None:
    """运动镜头超预算：从最后一镜往前，把没写动机的降级成固定。"""
    if len(shots) < 3:
        return
    moving = [s for s in shots if str(s.get("cameraMove") or "").strip() in MOVING_MOVES]
    allowance = int(len(shots) * MOVING_CAMERA_BUDGET)
    excess = len(moving) - allowance
    if excess <= 0:
        return
    for s in reversed(shots):
        if excess <= 0:
            break
        if str(s.get("cameraMove") or "").strip() not in ("", "固定"):
            fixes.append(f"#{s.get('no')} 运镜占比超 1/3，降为固定")
            s["cameraMove"] = "固定"
            s["cameraReason"] = ""
            excess -= 1


def fix_anchors(shots: List[dict], fixes: List[str]) -> None:
    for s in shots:
        a = str(s.get("anchor") or "").strip()
        if a and not _ANCHOR_RE.match(a):
            fixes.append(f"#{s.get('no')} 场景锚点 {a} 不合规格，置空待补")
            s["anchor"] = ""
        if not a:
            fixes.append(f"#{s.get('no')} 缺场景锚点，补 @SCN-01")
            s["anchor"] = "@SCN-01"


def fix_sizes(shots: List[dict], fixes: List[str]) -> None:
    for s in shots:
        if str(s.get("size", "")) not in VALID_SIZES:
            fixes.append(f"#{s.get('no')} 景别 {s.get('size')} 不在词表，改 MEDIUM")
            s["size"] = "MEDIUM"


def check_total_duration(shots: List[dict], fixes: List[str]) -> None:
    """总时长越界不能机械修（修哪个镜头都是猜），只记警告让判据/人工看。"""
    total = sum(float(s.get("durationSec") or 0) for s in shots)
    if shots and not (TOTAL_MIN_SEC <= total <= TOTAL_MAX_SEC):
        fixes.append(f"全片总时长 {total:.0f}s 超出 {TOTAL_MIN_SEC:.0f}-{TOTAL_MAX_SEC:.0f}s 目标区间，需人工权衡")


def enforce_storyboard_spec(payload: dict) -> Tuple[dict, List[str]]:
    """对 storyboard / revise 产物执行规格化。返回 (新 payload, 修复清单)。"""
    fixes: List[str] = []
    shots = payload.get("shots")
    if not isinstance(shots, list) or not shots:
        return payload, fixes
    fix_sizes(shots, fixes)
    fix_duration(shots, fixes)
    fix_one_action(shots, fixes)
    fix_camera_motivation(shots, fixes)
    fix_size_run(shots, fixes)
    fix_camera_ratio(shots, fixes)
    fix_anchors(shots, fixes)
    check_total_duration(shots, fixes)
    if fixes:
        payload["_specFixes"] = fixes
    return payload, fixes


def spec_summary(fixes: List[str]) -> str:
    if not fixes:
        return ""
    return f"规格引擎自动修复 {len(fixes)} 处：" + "；".join(fixes[:8])
