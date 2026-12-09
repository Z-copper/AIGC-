"""出片环节：调即梦 CLI（创作画布）把分镜镜头渲染成 mp4。

覆盖三个环节，都是「按镜头出视频」，差别只在选哪些镜头：
    media.sample   样片：只出第一镜，先看风格与人物
    media.render   全量：按分镜清单逐镜出
    media.redo     漂移重出：只出身份比对判定漂移的镜头

落位约定：
    <artifacts>/<runNo>/shots/S<两位镜号>.mp4
    payload 给 /artifacts/<runNo>/shots/... ，前端与下载都按这个取。

钱：
    JIMENG_VIDEO_MODE=real 才真跑，缺省 mock（不联网不花钱）。
    实测 720p 约 2 积分/秒：5 秒 10 分、10 秒 20 分。
    JIMENG_VIDEO_MAX_SHOTS 限单轮最多出几镜，防止一次跑飞。

模型限制（实测，写死在注释里免得再踩）：
    seedance_pro_fast 的 t2v 模式 materials max=0，**不接受任何参考图**；
    first_last_frame 只接受 1 张首帧。所以这里走 t2v 纯提示词，
    人物一致性靠提示词里的外观白描，不靠参考图。
    时长只有 5/10 秒两档（duration_ms 5000-10000 step 1000）。
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from agents.deterministic import MissingUpstream, _clip, _take
from agents.imagegen import _cfg as _img_cfg
from agents.imagegen import _cli, _canvas_id, _artifacts_root

STEPS = {"media.sample", "media.render", "media.redo"}

DEFAULT_MODEL = "seedance_pro_fast"   # Seedance 1.0 Fast：非会员可用，约 2 积分/秒
CREDIT_PER_SECOND = 2

SIZE_CN = {
    "EXTREME CLOSE UP": "大特写", "CLOSE UP": "近景", "MEDIUM CLOSE UP": "中近景",
    "MEDIUM": "中景", "MEDIUM FULL": "中全景", "FULL": "全景",
    "WIDE": "大全景", "EXTREME WIDE": "极远景", "OVER SHOULDER": "过肩",
}
MOVE_CN = {
    "固定": "机位固定不动", "推": "镜头缓慢推近", "拉": "镜头缓慢拉远",
    "摇": "镜头横摇", "移": "镜头横移", "跟": "镜头跟随主体",
    "升": "镜头升起", "降": "镜头下降", "环绕": "镜头环绕主体",
    "手持": "手持轻微晃动", "变焦": "变焦推近", "甩": "快速甩镜",
}


def _cfg() -> Dict[str, Any]:
    return {
        "mode": (os.environ.get("JIMENG_VIDEO_MODE") or "mock").strip().lower(),
        "model": os.environ.get("JIMENG_VIDEO_MODEL") or DEFAULT_MODEL,
        "max_shots": int(os.environ.get("JIMENG_VIDEO_MAX_SHOTS") or 3),
        "ratio": os.environ.get("JIMENG_IMAGE_RATIO") or "9:16",
        "resolution": os.environ.get("JIMENG_VIDEO_RESOLUTION") or "720p",
        "timeout": int(os.environ.get("JIMENG_VIDEO_TIMEOUT") or 420),
        # 首帧链：该镜已有首帧图就当首帧用，人脸锁得更死；none 则退回纯文生视频
        "chain": (os.environ.get("JIMENG_CHAIN") or "firstframe").strip().lower(),
        "style": os.environ.get("JIMENG_STYLE_NOTE")
        or "真人写实，电影质感，冷色环境光，浅景深，画面颗粒细腻",
    }


def enabled() -> bool:
    return _cfg()["mode"] == "real"


def clamp_duration(seconds: float) -> int:
    """模型只给 5/10 两档，就近取一档，别把 4 秒硬塞成 4。"""
    return 5 if float(seconds or 0) <= 7.5 else 10


def shot_prompt(shot: Dict[str, Any], scene: str, cast: List[Dict[str, Any]],
                style: str) -> str:
    """把一条分镜拼成视频提示词。

    规矩（同 shots/video-prompt.md）：只写拍得到的东西，写死景别/运镜/朝向，
    不写「不要崩坏」这类否定句（会把崩坏召回）。人物用外观白描写清楚，
    因为这个模型不收参考图。
    """
    size = SIZE_CN.get(str(shot.get("size") or ""), "中景")
    move = MOVE_CN.get(str(shot.get("cameraMove") or "固定"), "机位固定不动")
    action = _clip(shot.get("action"), 80) or "人物在画面内完成一个动作"

    cast_text = ""
    if cast:
        people = "；".join(f"{_clip(c.get('name'), 12)}（{_clip(c.get('look'), 60)}）"
                           for c in cast[:2])
        cast_text = f"出场人物：{people}。"
    scene_text = f"场景：{scene}。" if scene else ""

    return (f"{style}。竖屏构图。{scene_text}{cast_text}"
            f"镜头：{size}，{move}。"
            f"本镜头只做一件事：{action}。"
            "人物面朝或侧对镜头，脸部清晰可见，动作在画面内完整做完，"
            "结尾停在稳定画面。")


def _render_one(cfg: Dict[str, Any], canvas_id: str, prompt: str, title: str,
                seconds: int, out_path: Path, ref_resource: str = "") -> Dict[str, Any]:
    """出一段视频并下到 out_path。返回 {resourceId, credit}。

    ref_resource 给了就走首帧模式：画面从这一帧开始，人物的脸被钉住；
    不给就是纯文生视频（人物只靠提示词白描，容易漂）。
    """
    args = [
        "node", "create", "video",
        "--project-id", canvas_id,
        "--mode", "first_last_frame" if ref_resource else "t2v",
        "--model", cfg["model"],
        "--ratio", cfg["ratio"],
        "--resolution", cfg["resolution"],
        "--duration", str(seconds),
        "--count", "1",
        "--prompt", prompt,
        "--title", title,
    ]
    if ref_resource:
        args += ["--ref", f"res:{ref_resource}"]
    args += ["--non-interactive", "--format", "json"]
    created = _cli(args, timeout=120)

    node_id = (created.get("node") or {}).get("nodeId") or ""
    if not node_id:
        raise RuntimeError(f"{title}：建节点成功但没有 nodeId")

    ran = _cli(["node", "run", "--node-id", node_id, "--project-id", canvas_id,
                "--wait", "--timeout", "6m", "--non-interactive", "--format", "json"],
               timeout=cfg["timeout"])
    items = ran.get("items") or []
    resources = (items[0].get("resources") or []) if items else []
    if not resources:
        raise RuntimeError(f"{title}：提交成功但没有产物（items={len(items)}，node={node_id}）")
    rid = resources[0].get("resourceId") or ""
    if not rid:
        raise RuntimeError(f"{title}：产物里没有 resourceId")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    _cli(["resource", "download", rid, "--project-id", canvas_id,
          "--output", str(out_path), "--format", "json"], timeout=240)
    if not out_path.exists() or out_path.stat().st_size == 0:
        raise RuntimeError(f"{title}：下载完成但文件为空 {out_path}")
    return {"resourceId": rid, "credit": seconds * CREDIT_PER_SECOND}


def _inputs(out_dir: Path, run_no: str, upstream: str) -> tuple:
    """取分镜稿、场景与人物。缺分镜就没得拍。"""
    storyboard = _take(out_dir, run_no, upstream, "board.storyboard") or {}
    shots = storyboard.get("shots") or []
    if not shots:
        raise MissingUpstream("没有分镜稿（board.storyboard），出片没有输入")

    chars = (_take(out_dir, run_no, upstream, "story.characters") or {}).get("characters") or []
    world = _take(out_dir, run_no, upstream, "story.world") or {}
    scenes = world.get("scenes") or world.get("locations") or []
    scene_of = {str(s.get("anchor")): _clip(s.get("name") or s.get("desc"), 40) for s in scenes}
    return shots, chars, scene_of


def _select(step_key: str, shots: List[Dict[str, Any]], limit: int,
            variables: Dict[str, str]) -> List[Dict[str, Any]]:
    if step_key == "media.sample":
        return shots[:1]
    if step_key == "media.redo":
        drift = variables.get("driftShots") or ""
        picks = [int(x) for x in drift.replace(" ", "").split(",") if x.isdigit()]
        if picks:
            return [s for s in shots if int(s.get("no", 0)) in picks][:limit]
        return shots[:1]   # 没给漂移清单就重出第一镜，别默认全量重跑
    return shots[:limit]


def _chain_ref(cfg: Dict[str, Any], out_root: Path, run_no: str, shot_no: int) -> str:
    """取这一镜的首帧图资源，用作视频首帧；没有就返回空串（退回 t2v）。

    首帧图是 board.firstframe 出的，侧车 json 里存了 resourceId。
    没有首帧图不是错误——只是脸会更容易漂，所以返回空让上层如实记 firstFrame=none。
    """
    side = out_root / run_no / "boards" / "firstframe" / f"S{shot_no:02d}.json"
    if not side.exists():
        return ""
    try:
        return str((json.loads(side.read_text(encoding="utf-8")) or {}).get("resourceId") or "")
    except Exception:
        return ""


def build(step_key: str, out_dir, run_no: str, revision_no: int,
          variables: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """出一个出片环节的产物。"""
    variables = variables or {}
    cfg = _cfg()
    out_root = Path(out_dir)
    shots, chars, scene_of = _inputs(out_root, run_no, variables.get("upstreamRunNo", ""))

    picked = _select(step_key, shots, max(1, cfg["max_shots"]), variables)
    canvas_id = _canvas_id()

    clips: List[Dict[str, Any]] = []
    spent = 0
    for shot in picked:
        no = int(shot.get("no") or 0)
        seconds = clamp_duration(shot.get("durationSec"))
        prompt = shot_prompt(shot, scene_of.get(str(shot.get("anchor")), ""), chars, cfg["style"])

        rel = f"shots/S{no:02d}.mp4"
        path = out_root / run_no / rel
        side = path.with_suffix(".json")

        if path.exists() and path.stat().st_size > 0 and side.exists():
            meta = json.loads(side.read_text(encoding="utf-8")) or {}
            rid, credit, reused = meta.get("resourceId", ""), 0, True
            chain_ref = meta.get("refResource", "")
        else:
            chain_ref = _chain_ref(cfg, out_root, run_no, no) if cfg["chain"] == "firstframe" else ""
            got = _render_one(cfg, canvas_id, prompt, f"S{no:02d} {shot.get('action', '')[:10]}",
                              seconds, path, ref_resource=chain_ref)
            rid, credit, reused = got["resourceId"], got["credit"], False
            spent += credit
            try:
                side.write_text(json.dumps({
                    "resourceId": rid, "shotNo": no, "seconds": seconds,
                    "model": cfg["model"], "canvasId": canvas_id,
                    "refResource": chain_ref, "prompt": prompt,
                }, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass

        clips.append({
            "shotNo": no,
            "url": f"/artifacts/{run_no}/{rel}",
            "durationSec": float(seconds),
            "requestedSec": float(shot.get("durationSec") or 0),
            "size": shot.get("size"),
            "cameraMove": shot.get("cameraMove"),
            "action": _clip(shot.get("action"), 80),
            "resourceId": rid,
            "reused": reused,
            "firstFrame": "image" if chain_ref else "none",
        })

    return {
        "episodeNo": int(variables.get("episodeNo") or 1),
        "stepKey": step_key,
        "model": cfg["model"],
        "provider": "dreamina-canvas",
        "canvasId": canvas_id,
        "clips": clips,
        "totalSeconds": sum(c["durationSec"] for c in clips),
        "credit": spent,
        "estimatedCredits": spent,
    }
