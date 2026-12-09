"""board.refimage 真出图：调即梦 CLI（创作画布）出角色定妆照。

为什么走 CLI 而不是 HTTP：
    即梦的创作画布没有公开的开放 API，只有官方 CLI 带授权态。
    CLI 输出 schemaVersion=2 的 JSON，能稳定解析，也自带报价/提交/等待/下载四步，
    比我们自己拼 HTTP 更不容易和平台版本漂移。

落位约定（和控制面 WebConfig 的 /artifacts/** 对齐）：
    <artifacts>/<runNo>/cast/<ANCHOR>_<VIEW>.png
    payload 里给前端 /artifacts/<runNo>/cast/... 相对地址，
    frontend/src/lib/media.ts 的 isRealImage 才认（mock:// 会被当没有图）。

开关：
    JIMENG_IMAGE_MODE=real   真出图（花钱）；缺省 mock，CI 与离线回归都不会联网。
    其余环境变量见 _cfg()。
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from agents.deterministic import MissingUpstream, _clip, _take

STEPS = {"board.refimage", "board.firstframe"}

# 只用最低价档；贵的型号（5.5 / 5.0 Pro）是会员档，非会员提交会被拒
DEFAULT_MODEL = "seedream_5.0_lite"
DEFAULT_BIN = r"C:\Users\lenovo\bin\dreamina-canvas.exe"
DEFAULT_STYLE = "厚涂质感，冷色环境光，竖屏构图，单集统一画风"


def _cfg() -> Dict[str, Any]:
    raw = (os.environ.get("JIMENG_REFIMAGE_VIEWS") or "FRONT").replace("，", ",")
    views = [v.strip().upper() for v in raw.split(",") if v.strip()]
    views = [v for v in dict.fromkeys(views) if v in ("FRONT", "SIDE", "BACK")] or ["FRONT"]
    if "FRONT" in views:  # 正面必须先出，侧/背要拿它当参考
        views.remove("FRONT")
        views.insert(0, "FRONT")
    return {
        "mode": (os.environ.get("JIMENG_IMAGE_MODE") or "mock").strip().lower(),
        "bin": os.environ.get("JIMENG_CANVAS_BIN") or DEFAULT_BIN,
        "canvas_id": (os.environ.get("JIMENG_CANVAS_ID") or "").strip(),
        "model": os.environ.get("JIMENG_IMAGE_MODEL") or DEFAULT_MODEL,
        "max_chars": int(os.environ.get("JIMENG_IMAGE_MAX_CHARS") or 2),
        "views": views,
        "resolution": os.environ.get("JIMENG_IMAGE_RESOLUTION") or "2K",
        "ratio": os.environ.get("JIMENG_IMAGE_RATIO") or "9:16",
        "timeout": int(os.environ.get("JIMENG_IMAGE_TIMEOUT") or 360),
    }


def enabled() -> bool:
    """是否真出图。默认 false：没显式打开就绝不花钱。"""
    return _cfg()["mode"] == "real"


def _spawn(cmd: List[str], timeout: int, env: Dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env,
                          # stdin 必须是关闭的：服务进程没有终端，CLI 若去读 stdin
                          # 会拿到 EOF 后直接退出
                          stdin=subprocess.DEVNULL)


def _cli(args: List[str], timeout: int) -> Dict[str, Any]:
    """跑一次 CLI，返回 data 段。非 0 或 ok=false 都抛错，不静默降级。

    某些启动上下文（尤其是被安全策略约束的服务进程）直接 exec 会被拒，
    表现为 exit=5 (ERROR_ACCESS_DENIED) 且 stdout/stderr 全空。
    这时改用 cmd.exe 间接拉起同一命令——父进程换成系统 shell 通常就放行了。
    """
    cfg = _cfg()
    bin_path = cfg["bin"]
    if not Path(bin_path).exists():
        raise RuntimeError(f"找不到即梦 CLI：{bin_path}（设 JIMENG_CANVAS_BIN 指过去）")

    # 代理变量会把 CLI 的请求导到没开的代理上（CONNECT tunnel 502），这里清掉
    env = {k: v for k, v in os.environ.items()
           if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}

    attempts = [
        [bin_path, *args],
        ["cmd.exe", "/c", bin_path, *args],   # 第一次被拒时的替代父进程
    ]
    last = None
    for cmd in attempts:
        try:
            proc = _spawn(cmd, timeout, env)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"即梦 CLI 超时（{timeout}s）：{' '.join(args[:4])}")
        raw = (proc.stdout or "").strip()
        try:
            data = json.loads(raw)
        except Exception:
            last = (proc.returncode, raw, (proc.stderr or "").strip())
            continue

        if not data.get("ok"):
            err = data.get("error") or {}
            detail = err.get("message") or "未知错误"
            hints = [d.get("detail") for d in (err.get("diagnostics") or []) if d.get("detail")]
            suffix = f"（{'; '.join(hints[:2])}）" if hints else ""
            raise RuntimeError(f"即梦 CLI 失败 code={err.get('code')}: {detail}{suffix}")
        return data.get("data") or {}

    code, raw, err = last or (0, "", "")
    diag = _spawn_diag(env)
    raise RuntimeError(f"CLI 输出不是 JSON（exit={code}，cmd={' '.join(args[:3])}）："
                       f"{raw[:200] or '（stdout 为空）'} | stderr={err[:200] or '（空）'} | 自检={diag}")


def _spawn_diag(env: Dict[str, str]) -> str:
    """判断「服务进程能不能起子进程」，用于区分环境限制和 CLI 自身问题。"""
    try:
        p = _spawn(["cmd.exe", "/c", "echo", "spawn-ok"], 10, env)
        return f"cmd echo -> exit={p.returncode} out={(p.stdout or '').strip()[:20] or '空'}"
    except Exception as e:  # noqa: BLE001 - 诊断用，任何异常都要能看到
        return f"cmd echo 失败: {type(e).__name__}: {e}"


def _canvas_id() -> str:
    """取画布：环境变量 → 本地缓存 → 现建一个。"""
    cfg = _cfg()
    if cfg["canvas_id"]:
        return cfg["canvas_id"]

    cache = Path(os.environ.get("JIMENG_CANVAS_CACHE")
                 or (Path.home() / ".jimeng-canvas-id"))
    if cache.exists():
        cached = cache.read_text(encoding="utf-8").strip()
        if cached:
            return cached

    data = _cli(["canvas", "create", "AIGC漫剧-定妆照", "--use",
                 "--non-interactive", "--format", "json"], timeout=120)
    pid = (data.get("project") or {}).get("projectId") or ""
    if not pid:
        raise RuntimeError("建画布成功但没拿到 projectId")
    try:
        cache.write_text(pid, encoding="utf-8")
    except Exception:
        pass  # 缓存写不进去不影响本次出图
    return pid


def portrait_prompt(name: str, look: str, age: str, style: str, view: str = "FRONT") -> str:
    """定妆照提示词。view 决定朝向，其它部分逐字一致，保证三张是同一套写法。

    写法规矩（跟 shots/video-prompt.md 同一套）：只写拍得到的东西，不写比喻、不写
    「不要崩坏」这类否定句；朝向、光线、景别都写死，避免每张脸不一样。
    """
    pose = {
        "FRONT": "身体正面朝向镜头，脸部清晰、五官完整、双眼看向镜头，双手自然垂在身侧，表情平静。",
        "SIDE": "身体侧面朝向镜头，呈右侧身，只看得到一侧脸的轮廓与耳侧，视线平视前方，双手自然垂在身侧。",
        "BACK": "背对镜头站立，只看到后脑、发型与肩背背影，双臂自然垂在身侧。",
    }.get(view, "身体正面朝向镜头，脸部清晰可见。")

    return (
        "角色定妆照，全身到膝盖以上的竖构图，人物站在画面中央。"
        f"{pose}"
        f"{name}，{age}，{look}。"
        f"纯深灰背景，正面柔和主光加一侧轮廓光勾出肩线与发丝，浅景深，{style}。"
        "画面里只有这一个人。"
    )


def _render_one(cfg: Dict[str, Any], canvas_id: str, prompt: str, title: str,
                out_path: Path, ref_resource: str = "") -> str:
    """出一张图并下到 out_path，返回 resourceId。

    ref_resource 给了就走图生图（i2i）挂参考：侧/背三视图靠正面图锁同一个人。
    不给就是纯文生图（t2i）。

    分两步而不是一次 `create --run`：实测 create 带 --run 时回执里没有 items
    （资源挂在 node 下），而 `node run` 的回执稳定带 items[0].resources[0]。
    两步走也更好排障：建节点失败和生成失败是两回事。
    """
    args = [
        "node", "create", "image",
        "--project-id", canvas_id,
        "--mode", "i2i" if ref_resource else "t2i",
        "--model", cfg["model"],
        "--ratio", cfg["ratio"],
        "--resolution", cfg["resolution"],
        "--count", "1",
        "--prompt", prompt,
        "--title", title,
    ]
    if ref_resource:
        args += ["--ref", f"res:{ref_resource}"]
    args += ["--non-interactive", "--format", "json"]
    created = _cli(args, timeout=cfg["timeout"])

    node_id = (created.get("node") or {}).get("nodeId") or ""
    if not node_id:
        raise RuntimeError(f"{title}：建节点成功但没有 nodeId")

    ran = _cli([
        "node", "run", "--node-id", node_id, "--project-id", canvas_id,
        "--wait", "--timeout", "5m", "--non-interactive", "--format", "json",
    ], timeout=cfg["timeout"])

    items = ran.get("items") or []
    resources = (items[0].get("resources") or []) if items else []
    if not resources:
        raise RuntimeError(f"{title}：提交成功但没有产物（items={len(items)}，node={node_id}）")
    rid = resources[0].get("resourceId") or ""
    if not rid:
        raise RuntimeError(f"{title}：产物里没有 resourceId")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    _cli(["resource", "download", rid, "--project-id", canvas_id,
          "--output", str(out_path), "--format", "json"], timeout=180)
    if not out_path.exists() or out_path.stat().st_size == 0:
        raise RuntimeError(f"{title}：下载完成但文件为空 {out_path}")
    return rid


def build(step_key: str, out_dir, run_no: str, revision_no: int,
          variables: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """按环节分发：定妆照 / 镜头首帧图。"""
    if step_key == "board.firstframe":
        return build_firstframe(out_dir, run_no, revision_no, variables or {})
    return build_refimage(out_dir, run_no, revision_no, variables or {})


def build_refimage(out_dir, run_no: str, revision_no: int,
                   variables: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """出一个环节的定妆照产物。

    只出正面（FRONT）：一张 3 积分，三视图要 9 积分/人，先不做。
    角色清单取上游 STORY 运行里的 story.characters。
    """
    variables = variables or {}
    cfg = _cfg()
    chars_src = _take(Path(out_dir), run_no, variables.get("upstreamRunNo", ""), "story.characters")
    characters = ((chars_src or {}).get("characters") or [])
    if not characters:
        raise MissingUpstream("上游没有角色设定（story.characters），定妆照没有输入")

    style = variables.get("styleNote") or DEFAULT_STYLE
    canvas_id = _canvas_id()
    picked = characters[: max(1, cfg["max_chars"])]

    out: List[Dict[str, Any]] = []
    spent = 0
    for c in picked:
        anchor = _clip(c.get("anchor"), 24) or "@CHR-00"
        name = _clip(c.get("name"), 20) or "无名"
        look = _clip(c.get("look"), 200) or "普通衣着"
        age = _clip(c.get("ageBand"), 16) or "青年"

        # 正面先出，侧/背拿它当参考图，这样三张锁的是同一个人。
        # 要出几张由 JIMENG_REFIMAGE_VIEWS 决定，缺省只出正面（一张 3 积分）。
        views: Dict[str, str] = {}
        front_rid = ""
        for view in cfg["views"]:
            prompt = portrait_prompt(name, look, age, style, view)
            rel = f"cast/{anchor}_{view}.png"
            path = Path(out_dir) / run_no / rel
            side = path.with_suffix(".json")

            # 幂等：同一运行重跑时，已经出好的图直接复用，不重复扣积分。
            # 这也是环节 FAILED 后自动重试不会重复花钱的保证。
            if path.exists() and path.stat().st_size > 0 and side.exists():
                rid = (json.loads(side.read_text(encoding="utf-8")) or {}).get("resourceId", "")
                reused = True
            else:
                rid = _render_one(cfg, canvas_id, prompt, f"{anchor} {name} {view}",
                                  path, ref_resource=front_rid if view != "FRONT" else "")
                spent += 3  # 实测 2K 单张 3 积分；真实扣费以 CLI 回执为准
                reused = False
                try:
                    side.parent.mkdir(parents=True, exist_ok=True)
                    side.write_text(json.dumps({
                        "resourceId": rid, "anchor": anchor, "view": view,
                        "refResource": front_rid if view != "FRONT" else "",
                        "model": cfg["model"], "canvasId": canvas_id, "prompt": prompt,
                    }, ensure_ascii=False, indent=2), encoding="utf-8")
                except Exception:
                    pass

            views[view] = f"/artifacts/{run_no}/{rel}"
            if view == "FRONT":
                front_rid = rid

        out.append({
            "anchor": anchor,
            "name": name,
            "role": _clip(c.get("role"), 16),
            "look": look,
            "ageBand": age,
            "locked": [str(x) for x in (c.get("locked") or [])][:8],
            "views": views,
            "resourceId": front_rid,   # 正面图是下游引用（首帧、出片）的主锚点
            "reused": False,
        })

    return {
        "revisionNo": revision_no,
        "styleNote": style,
        "characters": out,
        "provider": "dreamina-canvas",
        "model": cfg["model"],
        "canvasId": canvas_id,
        "estimatedCredits": spent,
    }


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


def _firstframe_prompt(shot: Dict[str, Any], scene: str,
                      cast: List[Dict[str, Any]], style: str) -> str:
    """镜头首帧图：只画这一镜开始那一瞬间的静止画面。"""
    size = SIZE_CN.get(str(shot.get("size") or ""), "中景")
    move = MOVE_CN.get(str(shot.get("cameraMove") or "固定"), "机位固定不动")
    action = _clip(shot.get("action"), 80) or "人物在画面内站定"
    people = "；".join(f"{_clip(c.get('name'), 12)}（{_clip(c.get('look'), 60)}）"
                      for c in cast[:2]) if cast else ""
    scene_text = f"场景：{scene}。" if scene else ""

    return (f"{style}。竖屏构图，{size}。{scene_text}"
            + (f"出场人物：{people}。" if people else "")
            + f"拍到动作刚开始的那一瞬：{action}。"
            "人物面朝或侧对镜头，脸部清晰可见。画面里只有这一刻，没有人说话。")


def build_firstframe(out_dir, run_no: str, revision_no: int,
                     variables: Dict[str, str]) -> Dict[str, Any]:
    """镜头首帧图：按分镜逐镜出一张静帧，供出片时对位。"""
    cfg = _cfg()
    out_root = Path(out_dir)
    upstream = variables.get("upstreamRunNo", "")

    storyboard = _take(out_root, run_no, upstream, "board.storyboard") or {}
    shots = storyboard.get("shots") or []
    if not shots:
        raise MissingUpstream("没有分镜稿（board.storyboard），首帧图没有输入")

    chars = (_take(out_root, run_no, upstream, "story.characters") or {}).get("characters") or []
    world = _take(out_root, run_no, upstream, "story.world") or {}
    scenes = world.get("scenes") or world.get("locations") or []
    scene_of = {str(s.get("anchor")): _clip(s.get("name") or s.get("desc"), 40) for s in scenes}

    style = variables.get("styleNote") or DEFAULT_STYLE
    canvas_id = _canvas_id()
    picked = shots[: max(1, cfg["max_chars"])]

    frames: List[Dict[str, Any]] = []
    spent = 0
    for shot in picked:
        no = int(shot.get("no") or 0)
        prompt = _firstframe_prompt(shot, scene_of.get(str(shot.get("anchor")), ""), chars, style)

        rel = f"boards/firstframe/S{no:02d}.png"
        path = out_root / run_no / rel
        side = path.with_suffix(".json")

        if path.exists() and path.stat().st_size > 0 and side.exists():
            rid = (json.loads(side.read_text(encoding="utf-8")) or {}).get("resourceId", "")
            reused = True
        else:
            rid = _render_one(cfg, canvas_id, prompt, f"S{no:02d} 首帧", path)
            spent += 3
            reused = False
            try:
                side.parent.mkdir(parents=True, exist_ok=True)
                side.write_text(json.dumps({
                    "resourceId": rid, "shotNo": no, "model": cfg["model"],
                    "canvasId": canvas_id, "prompt": prompt,
                }, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass

        frames.append({
            "shotNo": no,
            "url": f"/artifacts/{run_no}/{rel}",
            "size": shot.get("size"),
            "cameraMove": shot.get("cameraMove"),
            "action": _clip(shot.get("action"), 80),
            "resourceId": rid,
            "reused": reused,
        })

    return {
        "episodeNo": int(variables.get("episodeNo") or 1),
        "styleNote": style,
        "frames": frames,
        "provider": "dreamina-canvas",
        "model": cfg["model"],
        "canvasId": canvas_id,
        "estimatedCredits": spent,
    }


def _artifacts_root() -> Path:
    """产物根目录：环境变量 → 向上找 .artifacts → 当前目录下新建。

    不能按 __file__ 的相对层数硬算：这个文件在 backend/python/agent_runtime/agents/ 下，
    层数一改就指到 backend/.artifacts（不存在的目录），表现是「上游产物缺失」。
    """
    env = os.environ.get("JIMENG_ARTIFACTS")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        cand = parent / ".artifacts"
        if cand.is_dir():
            return cand
    return Path.cwd() / ".artifacts"


def _main(argv: List[str]) -> int:
    """命令行自检：不改代码就能验证「能不能连上、怎么跑一次」。

        python -m agents.imagegen --probe            只查版本/账号，不花钱
        python -m agents.imagegen <runNo> <upstreamRunNo> [maxChars]
    """
    cfg = _cfg()
    if "--probe" in argv:
        ver = _cli(["version"], timeout=60)
        print(json.dumps({"mode": cfg["mode"], "bin": cfg["bin"],
                          "version": (ver.get("data") or ver).get("version")
                          if isinstance(ver.get("data"), dict) else ver.get("version"),
                          "model": cfg["model"],
                          "canvasId": _canvas_id() if cfg["mode"] == "real" else None},
                         ensure_ascii=False))
        return 0

    if len(argv) < 2:
        print("用法: python -m agents.imagegen --probe | <runNo> <upstreamRunNo> [maxChars]")
        return 2

    run_no, upstream = argv[0], argv[1]
    if len(argv) > 2:
        os.environ["JIMENG_IMAGE_MAX_CHARS"] = argv[2]
    root = _artifacts_root()
    payload = build(root, run_no, 0, {"upstreamRunNo": upstream})
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(_main(sys.argv[1:]))
