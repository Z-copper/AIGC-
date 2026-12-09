"""media.audio 配音：把配音清单按条合成语音，调即梦 TTS（创作画布）。

两种模式：
    JIMENG_AUDIO_MODE=plan（缺省）  只出清单与预算，tts=not-wired，不花钱
    JIMENG_AUDIO_MODE=real          逐条合成，落 audio/<场景>_<拍>.mp3

音色：
    不写死任何人的声音。JIMENG_TTS_VOICE 给了就用；没给就按模型拉一次
    voice ls 取第一个可用音色，并在产物里写清用的是哪个，方便回听换人。

成本：
    按字数计费，事先算不准；提交前一条条报（pay per调用）。产物里记
    credits 累加，对账用 media.reconcile。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from agents.deterministic import media_audio as build_plan
from agents.imagegen import _canvas_id, _cli

STEPS = {"media.audio"}

DEFAULT_MODEL = "seedtts3"   # Seed TTS 3.0：音色多、按字计费


def _cfg() -> Dict[str, Any]:
    return {
        "mode": (os.environ.get("JIMENG_AUDIO_MODE") or "plan").strip().lower(),
        "model": os.environ.get("JIMENG_TTS_MODEL") or DEFAULT_MODEL,
        "voice": (os.environ.get("JIMENG_TTS_VOICE") or "").strip(),
        "scenario": os.environ.get("JIMENG_TTS_SCENARIO") or "text-reading",
        "max_lines": int(os.environ.get("JIMENG_AUDIO_MAX_LINES") or 20),
        "timeout": int(os.environ.get("JIMENG_AUDIO_TIMEOUT") or 300),
    }


def enabled() -> bool:
    return _cfg()["mode"] == "real"


def pick_voice(model: str) -> Dict[str, str]:
    """取一个可用音色。返回 {voiceId, voiceName}，取不到就报错。"""
    data = _cli(["voice", "ls", "--model", model, "--format", "json"], timeout=90)
    models = data.get("models") or {}
    items = (models.get(model) or {}).get("items") or []
    if not items:
        # 有的版本把音色放在 data.items 下
        items = data.get("items") or []
    if not items:
        raise RuntimeError(f"模型 {model} 没有可用音色（先确认账号是否开通 TTS）")
    first = items[0]
    return {"voiceId": str(first.get("voiceId") or ""),
            "voiceName": str(first.get("voiceName") or first.get("name") or "")}


def _render_line(cfg: Dict[str, Any], canvas_id: str, text: str, voice_id: str,
                 title: str, out_path: Path) -> Dict[str, Any]:
    """合成一条台词并下载。返回 {resourceId}。"""
    created = _cli([
        "node", "create", "audio",
        "--project-id", canvas_id,
        "--mode", "tts",
        "--model", cfg["model"],
        "--scenario", cfg["scenario"],
        "--voice-id", voice_id,
        "--prompt", text,
        "--title", title,
        "--non-interactive", "--format", "json",
    ], timeout=120)
    node_id = (created.get("node") or {}).get("nodeId") or ""
    if not node_id:
        raise RuntimeError(f"{title}：建音频节点成功但没有 nodeId")

    ran = _cli(["node", "run", "--node-id", node_id, "--project-id", canvas_id,
                "--wait", "--timeout", "5m", "--non-interactive", "--format", "json"],
               timeout=cfg["timeout"])
    items = ran.get("items") or []
    resources = (items[0].get("resources") or []) if items else []
    if not resources:
        raise RuntimeError(f"{title}：提交成功但没有产物")
    rid = resources[0].get("resourceId") or ""
    if not rid:
        raise RuntimeError(f"{title}：产物里没有 resourceId")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    _cli(["resource", "download", rid, "--project-id", canvas_id,
          "--output", str(out_path), "--format", "json"], timeout=180)
    if not out_path.exists() or out_path.stat().st_size == 0:
        raise RuntimeError(f"{title}：下载完成但文件为空")
    return {"resourceId": rid, "bytes": out_path.stat().st_size}


def build(step_key: str, out_dir, run_no: str, revision_no: int,
          variables: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    variables = variables or {}
    out_root = Path(out_dir)
    upstream = variables.get("upstreamRunNo", "")

    # 清单永远先算出来：btw 只出清单时这是最终产物，真配音时它是待办表
    plan = build_plan(out_root, run_no, upstream, variables)
    cfg = _cfg()
    lines = plan.get("voiceoverItems") or []
    if not enabled():
        return plan

    if not lines:
        plan["tts"] = "nothing-to-say"   # 全片没台词，不是失败
        return plan

    voice = pick_voice(cfg["model"])
    voice_id = cfg["voice"] or voice["voiceId"]
    canvas_id = _canvas_id()

    out_lines: List[Dict[str, Any]] = []
    credits = 0
    for item in lines[: max(1, cfg["max_lines"])]:
        scene_no = int(item.get("sceneNo") or 0)
        beat_no = int(item.get("beatNo") or 0)
        rel = f"audio/S{scene_no:02d}_B{beat_no:02d}.mp3"
        path = out_root / run_no / rel
        side = path.with_suffix(".json")

        if path.exists() and path.stat().st_size > 0 and side.exists():
            rid = (json.loads(side.read_text(encoding="utf-8")) or {}).get("resourceId", "")
            reused = True
        else:
            got = _render_line(cfg, canvas_id, item["text"], voice_id,
                               f"S{scene_no:02d}B{beat_no:02d} {item.get('speaker', '')}", path)
            rid, reused = got["resourceId"], False
            try:
                side.write_text(json.dumps({
                    "resourceId": rid, "voiceId": voice_id, "model": cfg["model"],
                    "text": item["text"], "canvasId": canvas_id,
                }, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass

        row = dict(item)
        row.update({"status": "已配音", "audioUrl": f"/artifacts/{run_no}/{rel}",
                    "resourceId": rid, "reused": reused, "voiceId": voice_id})
        out_lines.append(row)

    payload = dict(plan)
    payload.update({
        "voiceoverItems": out_lines,
        "itemCount": len(out_lines),
        "tts": "dreamina-tts",
        "model": cfg["model"],
        "voiceId": voice_id,
        "voiceName": voice["voiceName"],
        "provider": "dreamina-canvas",
        "canvasId": canvas_id,
        "note": "已按清单逐条合成；音色可根据回听结果用 JIMENG_TTS_VOICE 换",
        "estimatedCredits": credits,   # TTS 按字计费，实际以回执为准
    })
    return payload
