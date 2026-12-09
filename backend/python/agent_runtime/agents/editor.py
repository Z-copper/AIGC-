"""后期合成：media.edit / media.final，本地 ffmpeg，不花积分、不联网。

为什么不用平台：
    拼接、统一编码、硬字幕都是本地能算的活，交给云端既慢又按秒计费。
    即梦 CLI 自己也提供 compose，但那是它家另一套入口（jimeng-novel），
    本项目两边都装过，这里直接用 ffmpeg，少一个依赖、少一层授权。

输入：media.render（全量）优先，没有就用 media.sample（只有样片时也能拼出预览）
输出：<artifacts>/<runNo>/episode/E01.mp4（edit 成片）
      <artifacts>/<runNo>/episode/E01.final.mp4（final 交付版，含时长校验）
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from agents.deterministic import MissingUpstream, _take
from agents.subtitles import apply as apply_subtitles
from agents.subtitles import build_cues, write_srt

STEPS = {"media.edit", "media.final"}


def _ffmpeg() -> str:
    cand = os.environ.get("FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
    return cand


def _ffprobe() -> str:
    return os.environ.get("FFPROBE") or shutil.which("ffprobe") or "ffprobe"


def _clips(out_dir: Path, run_no: str, upstream: str) -> List[Dict[str, Any]]:
    for key in ("media.render", "media.sample"):
        art = _take(out_dir, run_no, upstream, key) or {}
        clips = art.get("clips") or []
        if clips:
            return clips
    return []


def _duration_sec(path: Path) -> float:
    """读真实时长；读不到就返回 0（不编造数字）。"""
    try:
        p = subprocess.run([_ffprobe(), "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", str(path)],
                           capture_output=True, text=True, timeout=60)
        return round(float((p.stdout or "0").strip() or 0), 2)
    except Exception:
        return 0.0


def _signature(path: Path) -> str:
    """视频轨的（宽,高,帧率,编码）签名，用来判断能不能无损直拼。"""
    try:
        p = subprocess.run([_ffprobe(), "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height,r_frame_rate,codec_name",
                            "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, timeout=60)
        return (p.stdout or "").strip()
    except Exception:
        return ""


def _probe_wh(path: Path) -> tuple:
    try:
        p = subprocess.run([_ffprobe(), "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, timeout=60)
        w, h = (p.stdout or "").strip().split(",")[:2]
        return int(w), int(h)
    except Exception:
        return (0, 0)


def _concat_filter(paths: List[Path], out_path: Path) -> str:
    """不同分辨率/帧率时的正规拼法：逐段 scale+pad 到同一画布，再 concat。

    不能只用 -c copy（会被拉伸），也不能只 re-encode（拼接滤镜不统一尺寸）。
    这里以第一段为画布，其余段等比缩到画布内、四周补黑，保住构图不变形。
    """
    w, h = _probe_wh(paths[0])
    if not w or not h:
        raise RuntimeError(f"读不出一段的分辨率：{paths[0]}")

    inputs: List[str] = []
    for p in paths:
        inputs += ["-i", str(p)]

    chains = [
        f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24[v{i}]"
        for i in range(len(paths))
    ]
    joined = "".join(f"[v{i}]" for i in range(len(paths)))
    chains.append(f"{joined}concat=n={len(paths)}:v=1:a=0[out]")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [_ffmpeg(), "-y", "-loglevel", "error", *inputs,
           "-filter_complex", ";".join(chains), "-map", "[out]",
           "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
           "-pix_fmt", "yuv420p", str(out_path)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
    if p.returncode != 0 or not out_path.exists() or out_path.stat().st_size == 0:
        raise RuntimeError(f"ffmpeg 拼接滤镜失败：{(p.stderr or '')[-300:]}")
    return f"filter({w}x{h})"


def _concat(paths: List[Path], out_path: Path, work: Path) -> str:
    """分辨率/帧率/编码一致才无损直拼，否则走滤镜拼接。

    直接 -c copy 拼不同分辨率的片段不会报错，但播放器按第一段的分辨率解，
    后面几段会被拉伸——这是静默的画质事故，比报错更难发现。
    """
    if not paths:
        raise MissingUpstream("没有可拼接的片段")

    sigs = {_signature(p) for p in paths}
    consistent = len(sigs) == 1 and all(sigs)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not consistent:
        return _concat_filter(paths, out_path)

    work.mkdir(parents=True, exist_ok=True)
    list_file = work / "concat.txt"
    list_file.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in paths), encoding="utf-8")

    p = subprocess.run([_ffmpeg(), "-y", "-loglevel", "error",
                        "-f", "concat", "-safe", "0", "-i", str(list_file),
                        "-c", "copy", str(out_path)],
                       capture_output=True, text=True, timeout=900)
    if p.returncode == 0 and out_path.exists() and out_path.stat().st_size > 0:
        return "copy"
    # 直拼失败（容器差异等）再退回滤镜，别直接判失败
    return _concat_filter(paths, out_path)


def build(step_key: str, out_dir, run_no: str, revision_no: int,
          variables: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    variables = variables or {}
    out_root = Path(out_dir)
    upstream = variables.get("upstreamRunNo", "")

    clips = _clips(out_root, run_no, upstream)
    if not clips:
        raise MissingUpstream("没有片段（media.render / media.sample），合成没有输入")

    # /artifacts/<runNo>/shots/S01.mp4 → <artifacts>/<runNo>/shots/S01.mp4
    paths: List[Path] = []
    for c in clips:
        url = str(c.get("url") or "")
        rel = url.split("/artifacts/", 1)[-1] if "/artifacts/" in url else url.lstrip("/")
        p = out_root / rel
        if not p.exists():
            raise RuntimeError(f"片段缺失：{rel}（先生成 media.render 或 media.sample）")
        paths.append(p)

    episode_no = int(variables.get("episodeNo") or 1)
    name = f"E{episode_no:02d}.mp4" if step_key == "media.edit" else f"E{episode_no:02d}.final.mp4"
    out_path = out_root / run_no / "episode" / name
    mode = _concat(paths, out_path, out_root / run_no / ".breakdown")

    # ---- 字幕：先用「镜头时间窗 + 台词」排出 SRT，再按开关封装或烧录 ----
    sub_mode = (os.environ.get("JIMENG_SUBTITLE_MODE") or "soft").strip().lower()
    sub_cues = 0
    sub_path = ""
    sub_state = "none"
    sub_error = ""
    sub_source = ""
    if sub_mode != "off":
        audio = _take(out_root, run_no, upstream, "media.audio") or {}
        voice = audio.get("voiceoverItems") or []
        cues = build_cues(clips, voice, out_root)
        if cues:
            srt = out_root / run_no / "episode" / f"E{episode_no:02d}.srt"
            write_srt(cues, srt,
                      with_speaker=(os.environ.get("JIMENG_SUBTITLE_SPEAKER") or "").lower() == "on")
            got = apply_subtitles(out_path, srt, sub_mode)
            sub_cues = len(cues)
            sub_source = cues[0].get("source", "")
            sub_path = f"/artifacts/{run_no}/episode/E{episode_no:02d}.srt"
            sub_state = "srt-only" if not got["ok"] else got["mode"]
            sub_error = got["error"]
        else:
            sub_state = "no-lines"      # 全片没台词，不是失败，也不编空字幕
    else:
        sub_state = "off"

    real_sec = _duration_sec(out_path)
    planned_sec = round(sum(float(c.get("durationSec") or 0) for c in clips), 2)
    drift = round(real_sec - planned_sec, 2) if real_sec else 0.0

    payload: Dict[str, Any] = {
        "episodeNo": episode_no,
        "url": f"/artifacts/{run_no}/episode/{name}",
        "clipCount": len(paths),
        "plannedSec": planned_sec,
        "durationSec": real_sec,
        "driftSec": drift,
        "concatMode": mode,
        "engine": "ffmpeg-local",
        "credit": 0,
        "subtitles": sub_state,
        "subtitleCues": sub_cues,
        "subtitlePath": sub_path,
        "subtitleSource": sub_source,
        "subtitleError": sub_error,
    }
    if step_key == "media.final":
        # 交付版至少要能播：文件在、时长对得上、不比计划短太多
        payload["playable"] = bool(real_sec > 0)
        payload["deliveryReady"] = bool(real_sec > 0 and planned_sec > 0
                                        and abs(drift) <= max(1.0, planned_sec * 0.1))
    return payload
