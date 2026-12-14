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
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from agents.facecheck import compare as compare_faces

STEPS = {
    "board.assets",
    "board.anchor-check",
    "board.timing",
    "board.judge",
    "board.props",
    "media.estimate",
    "media.reserve",
    "media.reconcile",
    "media.audio",
    "media.sample-check",
    "media.identity",
}

# 单价与 media_gateway 的 PRICE_TABLE 同口径；改价要两处一起改，否则预估和账单会打架
PRICE = {"IMAGE": 2, "VIDEO": 8, "AUDIO": 1, "EDIT": 1}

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


# ------------------------------------------------------------------ 媒体账务


def _upstream_shots(out_dir: Path, run_no: str, upstream: str) -> tuple[int, float, int]:
    """(镜数, 总秒数, 角色数)。优先用时长排布，没有就从分镜稿算。"""
    timing = _take(out_dir, run_no, upstream, "board.timing")
    storyboard = _take(out_dir, run_no, upstream, "board.storyboard")
    shots = (storyboard or {}).get("shots", [])

    if timing and timing.get("shotCount"):
        shot_count = int(timing["shotCount"])
        total_sec = float(timing.get("totalSec") or 0)
    elif shots:
        shot_count = len(shots)
        total_sec = sum(float(s.get("durationSec") or 0) for s in shots)
    else:
        raise MissingUpstream(
            "找不到上游分镜数据（时长排布或分镜稿），算不出这一集的成本。"
            "先把「分镜资产」阶段跑到分镜稿通过"
        )

    assets = _take(out_dir, run_no, upstream, "board.assets") or {}
    chars = [a for a in assets.get("assets", []) if a.get("kind") == "角色"]
    if not chars:
        raw = _take(out_dir, run_no, upstream, "story.characters") or {}
        chars = raw.get("characters", [])
    return shot_count, round(total_sec, 1), len(chars)


def media_estimate(out_dir: Path, run_no: str, upstream: str, variables: Dict[str, str]) -> Dict[str, Any]:
    """按镜数/秒数 × 单价算出这一集的成本，逐项列清，便于用户判断贵在哪。"""
    shot_count, total_sec, char_count = _upstream_shots(out_dir, run_no, upstream)

    frames = shot_count + char_count * 3      # 每镜一张首帧 + 每个角色正侧背三视图
    lines = [
        {"channel": "IMAGE", "label": "首帧与三视图", "units": float(frames), "unitLabel": "镜",
         "unitCredit": PRICE["IMAGE"], "subtotal": int(frames * PRICE["IMAGE"])},
        {"channel": "VIDEO", "label": "镜头出片", "units": total_sec, "unitLabel": "秒",
         "unitCredit": PRICE["VIDEO"], "subtotal": int(round(total_sec * PRICE["VIDEO"]))},
        {"channel": "AUDIO", "label": "配音与字幕", "units": total_sec, "unitLabel": "秒",
         "unitCredit": PRICE["AUDIO"], "subtotal": int(round(total_sec * PRICE["AUDIO"]))},
        {"channel": "EDIT", "label": "剪辑合成", "units": float(shot_count), "unitLabel": "镜",
         "unitCredit": PRICE["EDIT"], "subtotal": int(shot_count * PRICE["EDIT"])},
    ]
    total = sum(line["subtotal"] for line in lines)
    try:
        episode_no = int(variables.get("episodeCount") or 1)
    except (TypeError, ValueError):
        episode_no = 1
    return {
        "episodeNo": 1,
        "shotCount": shot_count,
        "totalSeconds": total_sec,
        "lines": lines,
        "totalCredits": total,
        "note": f"{shot_count} 镜 / {total_sec:g} 秒 / {char_count} 个角色；单价取网关价格表",
    }


def _budget_of(variables: Dict[str, str]) -> int:
    try:
        return max(0, int(variables.get("budgetPerEpisode") or 0))
    except (TypeError, ValueError):
        return 0


def media_reserve(out_dir: Path, run_no: str, upstream: str, variables: Dict[str, str]) -> Dict[str, Any]:
    """预估多少就预占多少；预算不够要明说，不能默默往下跑。"""
    estimate = _latest(out_dir, run_no, "media.estimate")
    if not estimate:
        raise MissingUpstream("费用预估还没出，没法预占预算")
    reserved = int(estimate.get("totalCredits") or 0)
    limit = _budget_of(variables)
    remaining = limit - reserved
    return {"reserved": reserved, "limit": limit, "remaining": remaining, "ok": remaining >= 0}


def media_reconcile(out_dir: Path, run_no: str, upstream: str, variables: Dict[str, str]) -> Dict[str, Any]:
    """预估与实际预算对账。

    注意：这里比的是「预估价 vs 单集预算」，不是「预估 vs 平台实扣」——
    实扣明细在控制面的 budget_token 账上，agent 侧读不到数据库。
    真正的逐镜实扣对账在「对账中心」页（读的是控制面账单）。
    """
    estimate = _latest(out_dir, run_no, "media.estimate")
    if not estimate:
        raise MissingUpstream("没有费用预估，无法对账")
    est = int(estimate.get("totalCredits") or 0)
    budget = _budget_of(variables)
    diff = est - budget
    if budget == 0:
        note = "项目没设单集预算，只报预估价"
    elif diff > 0:
        note = f"预估比单集预算高 {diff} 积分，出片前需要调高预算或减镜头"
    else:
        note = f"预估在单集预算内，余 {-diff} 积分"
    return {"estimateCredits": est, "budgetCredits": budget, "diffCredits": diff,
            "overBudget": diff > 0, "note": note}


_BUILDERS = {}


def media_audio(out_dir: Path, run_no: str, upstream: str,
                variables: Dict[str, str]) -> Dict[str, Any]:
    """配音清单：把剧本台词切成待配音条目。

    TTS 还没接（要选音色、按字计费），所以这里只算清单和预算，
    status 一律「待配音」，不假装已经合成了音轨。
    """
    script = (_take(out_dir, run_no, upstream, "story.script")
              or _take(out_dir, run_no, variables.get("storyRunNo", ""), "story.script") or {})
    scenes = script.get("scenes") or []
    if not scenes:
        raise MissingUpstream("没有剧本（story.script），配音清单没有输入")

    chars = (_take(out_dir, run_no, upstream, "story.characters")
             or _take(out_dir, run_no, variables.get("storyRunNo", ""), "story.characters") or {})
    chars = chars.get("characters") or []
    name_of = {str(c.get("anchor")): _clip(c.get("name"), 20) for c in chars}

    items = []
    for scene in scenes:
        for i, beat in enumerate(scene.get("beats") or [], start=1):
            line = str(beat.get("dialogue") or "").strip()
            if not line:
                continue
            anchor = str(beat.get("characterAnchor") or "")
            cn = len(re.findall(r"[\u4e00-\u9fff]", line))
            items.append({
                "sceneNo": int(scene.get("no") or 0),
                "beatNo": i,
                "anchor": anchor,
                "speaker": name_of.get(anchor, anchor),
                "text": _clip(line, 120),
                "chars": cn,
                # 中文配音按 5 字/秒估，宁长不短，方便排时间轴
                "estSec": round(cn / 5.0, 1),
                "status": "待配音",
            })

    total_chars = sum(i["chars"] for i in items)
    return {
        "episodeNo": int(variables.get("episodeNo") or script.get("episodeNo") or 1),
        "voiceoverItems": items[:60],
        "itemCount": len(items),
        "totalChars": total_chars,
        "estSec": round(total_chars / 5.0, 1),
        "tts": "not-wired",
        "note": "TTS 未接入：清单与预算已就绪，接上音色后按本清单顺序逐条合成",
    }


def _check_clips(out_dir: Path, run_no: str, upstream: str,
                 step_key: str) -> list:
    art = _take(out_dir, run_no, upstream, step_key) or {}
    return art.get("clips") or []


def media_sample_check(out_dir: Path, run_no: str, upstream: str,
                       variables: Dict[str, str]) -> Dict[str, Any]:
    """样片检查：只做能机械判的事（文件在不在、时长、条数、模型）。

    人物长得像不像要人脸比对，那是另一件事，这里明确标出来，不放行也不假装。
    """
    clips = _check_clips(out_dir, run_no, upstream, "media.sample")
    if not clips:
        raise MissingUpstream("没有样片产物（media.sample）")

    items = []
    for c in clips:
        url = str(c.get("url") or "")
        rel = url.split("/artifacts/", 1)[-1] if "/artifacts/" in url else url.lstrip("/")
        exists = (Path(out_dir) / rel).exists()
        sec = float(c.get("durationSec") or 0)
        ok = exists and 4.0 <= sec <= 12.0
        items.append({
            "shotNo": int(c.get("shotNo") or 0),
            "rule": "样片段可播",
            "passed": ok,
            "message": "文件存在，时长 %.0f 秒" % sec if ok
                       else ("文件缺失：" + rel if not exists else "时长异常：%.1f 秒" % sec),
        })

    passed = sum(1 for i in items if i["passed"])
    return {
        "items": items,
        "passed": passed,
        "failed": len(items) - passed,
        "identityCheck": "not-wired",
        "note": "身份比对未接入（需人脸比对能力），本环节只做结构与时长校验",
    }


def _first_frame_dhash(path: Path, w: int = 9, h: int = 8) -> Optional[int]:
    """抽第一帧做 64 位 dHash。

    没有装人脸库也能算：用 ffmpeg 把首帧缩成 9x8 灰度再比相邻像素，
    得到的是「整幅画面的感知指纹」。它不是人脸识别——同一张脸换了背景/
    机位也会变——但对「同一镜位反复出、画面跑没跑」是真有信号的。
    能力边界写在产物里，不假装是人脸比对。
    """
    ffmpeg = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not Path(path).exists():
        return None
    try:
        proc = subprocess.run(
            [ffmpeg, "-v", "error", "-i", str(path),
             "-vf", f"select=eq(n\\,0),scale={w}:{h},format=gray",
             "-frames:v", "1", "-f", "rawvideo", "-"],
            capture_output=True, timeout=120)
        raw = proc.stdout or b""
        if len(raw) < w * h:
            return None
        bits = 0
        for row in range(h):
            base = row * w
            for col in range(w - 1):
                bits <<= 1
                if raw[base + col] > raw[base + col + 1]:
                    bits |= 1
        return bits
    except Exception:
        return None


def _hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def media_identity(out_dir: Path, run_no: str, upstream: str,
                   variables: Dict[str, str]) -> Dict[str, Any]:
    """逐镜身份校验：人脸区域比对优先，算不了才退回整幅画面 dHash。

    两档能力，靠 identityCheck 区分，绝不混说：
      - face-region：框出人脸再比 HOG 特征（有 opencv 时）。这是真正能回答
        「是不是同一个人」的一档，实测同人 0.18、异人 0.52~0.60。
      - dhash-frame：整幅画面感知指纹（没有 opencv 时）。只能说明「画面像不像」，
        换个机位同一个人也会被判漂移，所以必须如实标注。
    """
    clips = _check_clips(out_dir, run_no, upstream, "media.render")
    if not clips:
        raise MissingUpstream("没有全量出片产物（media.render）")

    # 阈值默认由实际后端决定（SFace 0.55 / HOG 0.32 尺度不同），
    # 只有显式设了 JIMENG_IDENTITY_MAX_DIST 才覆盖。
    explicit: Optional[float] = None
    raw = os.environ.get("JIMENG_IDENTITY_MAX_DIST")
    if raw:
        try:
            explicit = float(raw)
        except ValueError:
            explicit = None

    shots: List[tuple] = []
    exists_map: Dict[int, bool] = {}
    for c in clips:
        no = int(c.get("shotNo") or 0)
        url = str(c.get("url") or "")
        rel = url.split("/artifacts/", 1)[-1] if "/artifacts/" in url else url.lstrip("/")
        path = Path(out_dir) / rel
        exists_map[no] = path.exists()
        if path.exists():
            shots.append((no, path))

    missing = [no for no, ok in exists_map.items() if not ok]

    face: Optional[Dict[str, Any]] = None
    face_error = ""
    if shots:
        try:
            face = compare_faces(shots, threshold=explicit)
        except Exception as exc:      # 人脸比对失败不该让整环节炸掉
            face = None
            face_error = str(exc)[:120]

    if face and face.get("backend") not in (None, "none") and face.get("items"):
        max_dist = float(face.get("maxDistance") or 0.55)
        backend = str(face.get("backend") or "")
        items = []
        for row in face["items"]:
            items.append({
                "shotNo": row["shotNo"],
                "exists": True,
                "plannedSec": next((float(c.get("durationSec") or 0)
                                    for c in clips if int(c.get("shotNo") or 0) == row["shotNo"]), 0.0),
                "found": row.get("found"),
                "box": row.get("box"),
                "distance": row.get("distance"),
                "verdict": row.get("verdict"),
            })
        for no in missing:
            items.append({"shotNo": no, "exists": False, "plannedSec": 0.0,
                          "found": False, "box": None, "distance": None, "verdict": "文件缺失"})
        items.sort(key=lambda i: i["shotNo"])
        how = ("SFace 128 维人脸特征（余弦距离）" if "sface" in backend
               else "HOG 特征（余弦距离）")
        return {
            "items": items,
            "shotCount": len(items),
            "missing": missing,
            "drifted": face.get("drifted") or [],
            "faceMissing": face.get("faceMissing") or [],
            "identityCheck": "face-region",
            "backend": backend,
            "baselineShot": face.get("baselineShot"),
            "maxDistance": max_dist,
            "avgDistance": face.get("avgDistance"),
            "note": (f"{how}；阈值 {max_dist} 已按后端标定，可用 JIMENG_IDENTITY_MAX_DIST 覆盖。"
                     "仍不是万无一失：浓妆、大角度侧脸、双胞胎可能判错"),
        }

    # ---- 兜底：整幅画面 dHash（阈值用 0.25，即 16/64 比特）----
    max_dist = explicit if explicit is not None else 0.25
    items = []
    base_hash: Optional[int] = None
    drifted: List[int] = []
    for c in clips:
        no = int(c.get("shotNo") or 0)
        path = next((p for n, p in shots if n == no), None)
        digest = _first_frame_dhash(path) if path is not None else None
        if digest is not None and base_hash is None:
            base_hash = digest
        dist = _hamming(base_hash, digest) if (digest is not None and base_hash is not None) else None
        if dist is not None and dist > int(max_dist * 64):
            drifted.append(no)
        items.append({
            "shotNo": no,
            "exists": path is not None,
            "plannedSec": float(c.get("durationSec") or 0),
            "found": False,
            "box": None,
            "dhash": f"{digest:016x}" if digest is not None else "",
            "distance": dist,
            "verdict": ("文件缺失" if path is None
                        else ("指纹不可算" if digest is None
                              else ("偏离基准" if (dist or 0) > int(max_dist * 64) else "接近基准"))),
        })

    computable = [i for i in items if i["distance"] is not None]
    return {
        "items": items,
        "shotCount": len(items),
        "missing": missing,
        "drifted": drifted,
        "faceMissing": [],
        "identityCheck": "dhash-frame",
        "backend": "dhash",
        "maxDistance": int(max_dist * 64),
        "avgDistance": (round(sum(i["distance"] for i in computable) / len(computable), 1)
                        if computable else None),
        "note": ("未能启用人脸比对（opencv 不可用或首帧读不到" +
                 (f"：{face_error}" if face_error else "") +
                 "），退回整幅画面 dHash：只能反映画面整体相似度，不能替代人脸识别"),
    }


# 注册表必须放在所有 builder 之后：Python 在模块加载时求值，
# 放到定义前会 NameError（这几个是后加环节时踩过的）
_BUILDERS = {
    "board.assets": board_assets,
    "board.anchor-check": board_anchor_check,
    "board.timing": board_timing,
    "board.judge": board_judge,
    "board.props": board_props,
    "media.estimate": media_estimate,
    "media.reserve": media_reserve,
    "media.reconcile": media_reconcile,
    "media.audio": media_audio,
    "media.sample-check": media_sample_check,
    "media.identity": media_identity,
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
