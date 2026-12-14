"""字幕：从「成片时间轴 + 台词」算出 SRT，再交给 ffmpeg 封装或烧录。

为什么这块能本地算：
    字幕不需要理解语义，只需要三个确定性输入——镜头的起止时间、台词文本、
    每句话大致念多久。这三样在产物里都有（media.render 的 durationSec、
    media.audio 的 voiceoverItems）。云端字幕服务按分钟计费，本地算一分不花。

时间轴怎么排（重点）：
    1. 镜头窗口：按 clips 的 durationSec 累加，得到每个镜头的 [start, end]。
    2. 台词顺序：voiceoverItems 本来就是剧本顺序，直接顺序吃。
    3. 一条台词优先落在它开始时的那个镜头窗口内；窗口装不下就顺延到下个窗口，
       并且**宁可把后半句截短，也不跨镜头跨着念**——跨镜头的字幕观众根本读不到。
    4. 长台词先按标点切成 <=MAX_CHARS 的小句，每句按字数分配秒数（中文 5 字/秒）。

诚实边界：
    - 这是「按字数估算」的时间轴，不是语音强制对齐（forced alignment）。
      真配音接上后可换成读 mp3 真实时长，精度会明显提升；代码里已预留
      （voiceoverItems 里带 audioUrl 时会先 ffprobe 出真实秒数）。
    - 没有台词就不出字幕，subtitleLines=0，不编空字幕充数。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
# 中文按 5 字/秒估朗读速度，和 deterministic.media_audio 的口径保持一致
CHARS_PER_SEC = 5.0
MAX_CHARS = 18          # 单条字幕上限，超过就切
MIN_SEC = 0.9           # 一条字幕最短展示时间，太短观众读不完


def _ffmpeg() -> str:
    return os.environ.get("FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"


def _ffprobe() -> str:
    return os.environ.get("FFPROBE") or shutil.which("ffprobe") or "ffprobe"


def _media_sec(path: Path) -> float:
    """读音频/视频真实时长；读不到返回 0，不编数字。"""
    try:
        p = subprocess.run([_ffprobe(), "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", str(path)],
                           capture_output=True, text=True, timeout=60)
        return round(float((p.stdout or "0").strip() or 0), 3)
    except Exception:
        return 0.0


def _char_count(text: str) -> int:
    """念出来的字数：中文字符按 1，英文按 0.5（比中文快一倍左右）。"""
    cjk = len(CJK_RE.findall(text))
    other = len(re.sub(r"[\s\u4e00-\u9fff]", "", text))
    return cjk + other * 0.5


def split_line(text: str, limit: int = MAX_CHARS) -> List[str]:
    """按标点切小句，再按长度合并；太长的硬切。

    字幕断句必须落在标点上，否则观众会读到半句被切断的话。
    """
    text = (text or "").strip()
    if not text:
        return []
    parts = [p for p in re.split(r"(?<=[，。！？；：、…,.!?;:])", text) if p.strip()]
    out: List[str] = []
    buf = ""
    for p in parts:
        while len(p) > limit:              # 单句就超长：硬切，别让它整条超标
            if buf:
                out.append(buf)
                buf = ""
            out.append(p[:limit])
            p = p[limit:]
        if len(buf) + len(p) <= limit:
            buf += p
        else:
            if buf:
                out.append(buf)
            buf = p
    if buf:
        out.append(buf)
    return [o.strip() for o in out if o.strip()]


def _srt_time(sec: float) -> str:
    if sec < 0:
        sec = 0.0
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def windows(clips: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """把片段时长累加成镜头时间窗。"""
    out, t = [], 0.0
    for c in clips:
        dur = float(c.get("durationSec") or 0)
        if dur <= 0:
            continue
        out.append({"shotNo": int(c.get("shotNo") or 0),
                    "start": round(t, 3), "end": round(t + dur, 3)})
        t += dur
    return out


def build_cues(clips: List[Dict[str, Any]], voice_items: List[Dict[str, Any]],
               out_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    """排出每条字幕的 [start, end]。台词顺序 = 剧本顺序，不做语义重排。"""
    wins = windows(clips)
    if not wins or not voice_items:
        return []

    cues: List[Dict[str, Any]] = []
    wi = 0
    cursor = wins[0]["start"]

    for item in voice_items:
        text = str(item.get("text") or "").strip()
        if not text:
            continue

        # 真配音存在时用音频真实时长，比字数估算准
        real_sec = 0.0
        url = str(item.get("audioUrl") or "")
        if url and out_root is not None:
            rel = url.split("/artifacts/", 1)[-1] if "/artifacts/" in url else url.lstrip("/")
            real_sec = _media_sec(out_root / rel)

        chunks = split_line(text)
        if not chunks:
            continue
        # 整条台词的预算秒数，按各小句字数比例分配
        total_chars = sum(max(_char_count(c), 0.5) for c in chunks) or len(chunks)
        total_sec = real_sec if real_sec > 0 else max(total_chars / CHARS_PER_SEC, MIN_SEC)

        for chunk in chunks:
            share = max(_char_count(chunk), 0.5) / total_chars
            want = max(total_sec * share, MIN_SEC)

            # 光标走过头就换下一个镜头窗口
            while wi < len(wins) and cursor >= wins[wi]["end"] - 0.02:
                wi += 1
                if wi < len(wins):
                    cursor = wins[wi]["start"]
            if wi >= len(wins):
                break                     # 片尾之后不再排，宁可少不编造

            win = wins[wi]
            start = max(cursor, win["start"])
            end = min(start + want, win["end"] - 0.03)

            while end - start < 0.4:      # 连续短镜头也要继续向后寻找可用窗口
                wi += 1
                if wi >= len(wins):
                    break
                win = wins[wi]
                start = win["start"]
                end = min(start + want, win["end"] - 0.03)
            if wi >= len(wins):
                break

            cues.append({
                "index": len(cues) + 1,
                "shotNo": win["shotNo"],
                "start": round(start, 3),
                "end": round(end, 3),
                "text": chunk,
                "speaker": str(item.get("speaker") or ""),
                "source": "tts-duration" if real_sec > 0 else "char-weighted",
            })
            cursor = end + 0.03

    return cues


def write_srt(cues: List[Dict[str, Any]], path: Path,
              with_speaker: bool = False) -> Path:
    """写标准 SRT（UTF-8，无 BOM）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    blocks: List[str] = []
    for c in cues:
        text = f"{c['speaker']}：{c['text']}" if (with_speaker and c.get("speaker")) else c["text"]
        blocks.append(f"{c['index']}\n{_srt_time(c['start'])} --> {_srt_time(c['end'])}\n{text}\n")
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path


def _escape_for_filter(p: Path) -> str:
    """ffmpeg 滤镜里的 Windows 路径要这样写：C\\:/a/b.srt，冒号和反斜杠都得转义。"""
    s = p.resolve().as_posix()
    s = s.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    return f"'{s}'"


def apply(video: Path, srt: Path, mode: str) -> Dict[str, Any]:
    """把字幕并进成片。mode: soft（默认，可关）| burn（烧进画面）| off。

    失败不抛异常：字幕是增强项，不该让一条已经能播的成片变成 FAILED。
    调用方把返回的 ok/error 写进产物，让人看得见。
    """
    if mode == "off" or not srt.exists():
        return {"mode": "none", "ok": False, "error": "字幕关闭或文件不存在"}

    tmp = video.with_name(video.stem + ".sub.mp4")
    if mode == "burn":
        style = ("FontName=Microsoft YaHei,FontSize=20,PrimaryColour=&H00FFFFFF,"
                 "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,MarginV=36")
        cmd = [_ffmpeg(), "-y", "-loglevel", "error", "-i", str(video),
               "-vf", f"subtitles={_escape_for_filter(srt)}:force_style='{style}'",
               "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
               "-pix_fmt", "yuv420p", "-c:a", "copy", str(tmp)]
    else:
        # 软字幕：视频流直接复制，字幕作为独立轨，播放器可关可换
        cmd = [_ffmpeg(), "-y", "-loglevel", "error", "-i", str(video), "-i", str(srt),
               "-map", "0:v", "-map", "0:a?", "-map", "1:s",
               "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text",
               "-metadata:s:s:0", "language=chi", str(tmp)]

    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"mode": mode, "ok": False, "error": str(exc)}
    if p.returncode != 0 or not tmp.exists() or tmp.stat().st_size == 0:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        return {"mode": mode, "ok": False,
                "error": (p.stderr or "ffmpeg 无输出")[-300:]}
    tmp.replace(video)
    return {"mode": mode, "ok": True, "error": ""}
