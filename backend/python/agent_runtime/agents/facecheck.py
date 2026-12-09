"""人脸区域比对：回答「这段视频里的人还是不是同一个人」。

这是什么、不是什么：
    这是「人脸区域检测 + 区域内描述子比对」，比整幅画面 dHash 强不少——
    先把脸框出来，再只比这张脸，背景和机位变化不会再被算成「换了个人」。
    但它**不是深度学习人脸识别**（没有人脸 embedding），浓妆、大角度侧脸、
    同卵双胞胎仍可能判错。identityCheck / backend 会把等级写在产物里，判据也
    强制要求如实声明，不许把「画面有点像」说成「同一张脸」。

三档后端，按可用性自动选，共用同一个 compare() 接口：
    1. cv2-haar     有 opencv 时用 Haar 级联检测（自带模型，不下载权重）
    2. skin-region  零依赖兜底：YCbCr 肤色分割 + 连通域 + 几何约束挑人脸
    （insightface 档留了接口位，接上后把 backend 改成 face-embedding 即可）

为什么要有零依赖那档：
    本机 venv 里 cv2/numpy/PIL 一个都没装，而 pip 的 wheel 域名
    files.pythonhosted.org 在这是完全不通的（索引能通、轮子下不下来），
    所以「装个 opencv」这条路当场走不了。与其写一个注定 ImportError 的分支，
    不如给一个当场能算的实现，并把精度等级如实标出来。

零依赖怎么读帧：
    ffmpeg 输出 rawvideo/rgb24，Python 按字节直接算，不需要 numpy / PIL。
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

FRAME_WIDTH = 320        # 检测分辨率：再大纯 Python 太慢，再小脸就糊了
AREA_MIN = 0.0012        # 中景里一张脸约 0.3%~2%，低于 0.12% 基本是噪点
AREA_MAX = 0.10          # 超过 10% 多半是整片肤色（暖光墙、天空、手臂）
FILL_MIN = 0.45          # 连通域占其外接框的比例，太低说明是碎块
# 正脸外接框接近 1:1；0.62~1.45 能排掉「暖光砖墙条」这类长条误检
ASPECT_MIN, ASPECT_MAX = 0.62, 1.45
SYM_MIN = 0.55           # 左右对称度下限：脸有中轴，墙面/器物没有


def _ffmpeg() -> str:
    return os.environ.get("FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"


def _ffprobe() -> str:
    return os.environ.get("FFPROBE") or shutil.which("ffprobe") or "ffprobe"


def _probe_wh(path: Path) -> Tuple[int, int]:
    try:
        p = subprocess.run([_ffprobe(), "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height", "-of", "csv=p=0",
                            str(path)], capture_output=True, text=True, timeout=60)
        w, h = (p.stdout or "").strip().split(",")[:2]
        return int(w), int(h)
    except Exception:
        return 0, 0


def grab_frame(path: Path, width: int = FRAME_WIDTH) -> Optional[Tuple[int, int, bytes]]:
    """取第一帧 RGB24 原始字节；读不到返回 None（交给上层退化，不抛）。"""
    if not Path(path).exists():
        return None
    w0, h0 = _probe_wh(path)
    if not w0 or not h0:
        return None
    tw = min(width, w0)
    th = max(2, int(round(h0 * tw / w0 / 2)) * 2)
    try:
        p = subprocess.run(
            [_ffmpeg(), "-v", "error", "-i", str(path),
             "-vf", f"select=eq(n\\,0),scale={tw}:{th},format=rgb24",
             "-frames:v", "1", "-f", "rawvideo", "-"],
            capture_output=True, timeout=180)
    except Exception:
        return None
    raw = p.stdout or b""
    need = tw * th * 3
    if len(raw) < need:
        return None
    return tw, th, raw[:need]


def _model_dir() -> Path:
    return Path(os.environ.get("JIMENG_VISION_DIR")
                or Path(__file__).resolve().parents[4] / "models" / "vision")


def _ascii_safe(src: Path) -> Optional[str]:
    """把模型文件交到 cv2 手上，绕开中文路径。

    opencv 的 FileStorage / dnn 读模型都打不开含中文的路径（本项目根目录
    就叫「AIGC漫剧自动化」）：Haar 报 "Can't open file ... in read mode"
    然后静默返回空结果，onnx 直接抛 Bad argument。所以复制到纯 ASCII 的
    临时目录再加载；模型本体仍放项目里，只在加载时做这次拷贝。
    """
    if not src.exists():
        return None
    try:
        str(src).encode("ascii")
        return str(src)
    except UnicodeEncodeError:
        import tempfile
        safe = Path(tempfile.gettempdir()) / "aigc-cv-models" / src.name
        try:
            safe.parent.mkdir(parents=True, exist_ok=True)
            if not safe.exists() or safe.stat().st_size != src.stat().st_size:
                shutil.copy2(src, safe)
            return str(safe)
        except Exception:
            return None


def _haar_model() -> Optional[str]:
    """Haar 级联（opencv 自带，YuNet 不可用时的兜底）。"""
    try:
        import cv2
    except Exception:
        return None
    env = os.environ.get("JIMENG_HAAR_MODEL")
    cand = Path(env) if env else Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    return _ascii_safe(cand)


_YUNET_CACHE: Dict[str, Any] = {}
_SFACE_CACHE: Dict[str, Any] = {}


def _yunet(size: Tuple[int, int]) -> Optional[Any]:
    """YuNet 人脸检测器（DNN）。比 Haar 稳得多，是首选。"""
    path = _ascii_safe(_model_dir() / "yunet.onnx")
    if not path:
        return None
    try:
        import cv2
        key = f"{path}|{size[0]}x{size[1]}"
        if key not in _YUNET_CACHE:
            det = cv2.FaceDetectorYN_create(path, "", size, 0.6, 0.3, 50)
            if det is None:
                return None
            _YUNET_CACHE[key] = det
        det = _YUNET_CACHE[key]
        det.setInputSize(size)
        return det
    except Exception:
        return None


def _sface() -> Optional[Any]:
    """SFace 人脸特征提取器（128 维 embedding）。"""
    path = _ascii_safe(_model_dir() / "sface.onnx")
    if not path:
        return None
    try:
        import cv2
        if path not in _SFACE_CACHE:
            _SFACE_CACHE[path] = cv2.FaceRecognizerSF_create(path, "")
        return _SFACE_CACHE[path]
    except Exception:
        return None


def _detect_yunet(frame: Tuple[int, int, bytes]) -> Optional[List[Dict[str, Any]]]:
    """YuNet 检测，按面积排序返回（带 15 维原始行，SFace 对齐要用）。"""
    try:
        import cv2
        import numpy as np
    except Exception:
        return None
    w, h, raw = frame
    det = _yunet((w, h))
    if det is None:
        return None
    try:
        img = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)
        bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
        _, faces = det.detect(bgr)
        if faces is None or len(faces) == 0:
            return None
        rows = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
        return [{"x": int(f[0]), "y": int(f[1]), "w": int(f[2]), "h": int(f[3]),
                 "score": round(float(f[14]), 4) if len(f) > 14 else 0.0,
                 "row": f} for f in rows[:3]]
    except Exception:
        return None


def _sface_feature(frame: Tuple[int, int, bytes], row: Any) -> Optional[Any]:
    """按检测行做人脸对齐，再抽 128 维特征。对齐是 SFace 精度的关键。"""
    try:
        import cv2
        import numpy as np
    except Exception:
        return None
    w, h, raw = frame
    rec = _sface()
    if rec is None:
        return None
    try:
        img = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)
        bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
        return np.asarray(rec.feature(rec.alignCrop(bgr, row)), dtype="float32").ravel()
    except Exception:
        return None


def _hog(gray: Any) -> Optional[Any]:
    """64x64 人脸灰度图 → HOG 特征（8x8 格、9 个方向 bin、2x2 块 L2 归一化）。

    为什么不用 dHash：把脸缩成 9x8 只剩 64 个比特，两个人的脸很容易撞。
    实测同一帧里「雨夜女子 vs 仙侠剑修」dHash 距离只有 0.28，等于分不开。
    HOG 记录的是五官边缘的方向分布，对光照不敏感、对人脸有真辨识力——
    它不是 ArcFace 那种 embedding，但足够回答「这是不是同一个人」。
    """
    try:
        import cv2
        import numpy as np
    except Exception:
        return None
    try:
        g = gray.astype(np.float32)
        gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
        mag = cv2.magnitude(gx, gy)
        ang = np.mod(np.arctan2(gy, gx), np.pi) * (180.0 / np.pi)

        cells, nbins = 8, 9
        cell = gray.shape[0] // cells
        bins = np.clip((ang // (180.0 / nbins)).astype(np.int32), 0, nbins - 1)
        hist = np.zeros((cells, cells, nbins), np.float32)
        for cy in range(cells):
            for cx in range(cells):
                sl = (slice(cy * cell, (cy + 1) * cell), slice(cx * cell, (cx + 1) * cell))
                np.add.at(hist[cy, cx], bins[sl].ravel(), mag[sl].ravel())

        blocks = []
        for by in range(cells - 1):
            for bx in range(cells - 1):
                v = hist[by:by + 2, bx:bx + 2, :].ravel()
                n = float(np.sqrt((v * v).sum())) + 1e-6
                blocks.append(v / n)
        return np.concatenate(blocks).astype(np.float32)
    except Exception:
        return None


def _face_gray(frame: Tuple[int, int, bytes], box: Dict[str, int], size: int = 64) -> Optional[Any]:
    """按框取人脸，中心裁掉外沿后缩到 64x64 灰度。"""
    try:
        import cv2
        import numpy as np
        w, h, raw = frame
        img = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)
        cx, cy = box["x"] + box["w"] / 2.0, box["y"] + box["h"] / 2.0
        hw, hh = box["w"] * 0.40, box["h"] * 0.40
        x0, y0 = max(0, int(cx - hw)), max(0, int(cy - hh))
        x1, y1 = min(w, int(cx + hw)), min(h, int(cy + hh))
        roi = img[y0:y1, x0:x1]
        if roi.size == 0 or roi.shape[0] < 8 or roi.shape[1] < 8:
            return None
        gray = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)
        return cv2.resize(gray, (size, size), interpolation=cv2.INTER_AREA)
    except Exception:
        return None


def _skin_ratio(img: Any, box: Tuple[int, int, int, int]) -> float:
    """框内肤色像素占比（numpy 版，只在 cv2 分支里用）。

    这条是排掉「暖光窗户 / 灯箱 / 深色标牌」最有效的一关：
    实测同一帧里真脸 0.53，远处窗户 0.11，积水反光 0.41。
    """
    try:
        import numpy as np
        x, y, bw, bh = box
        roi = img[max(0, y):y + bh, max(0, x):x + bw].astype(np.int32)
        if roi.size == 0:
            return 0.0
        r, g, b = roi[:, :, 0], roi[:, :, 1], roi[:, :, 2]
        yy = (77 * r + 150 * g + 29 * b) >> 8
        cb = 128 + ((-43 * r - 85 * g + 128 * b) >> 8)
        cr = 128 + ((128 * r - 107 * g - 21 * b) >> 8)
        m = (yy > 55) & (cb >= 77) & (cb <= 127) & (cr >= 133) & (cr <= 173)
        return float(m.mean())
    except Exception:
        return 0.0


def _detect_cv2(frame: Tuple[int, int, bytes]) -> Optional[List[Tuple[int, int, int, int]]]:
    """有 opencv 就用 Haar 检测框。没装/模型打不开返回 None，由调用方降级。"""
    try:
        import cv2
        import numpy as np
    except Exception:
        return None
    model = _haar_model()
    if not model:
        return None
    try:
        w, h, raw = frame
        img = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
        cas = cv2.CascadeClassifier(model)
        if cas.empty():
            return None

        # 1) 多组参数各扫一遍。真脸会被多组参数反复检出，误检通常只在宽松组出现，
        #    所以「投票数」本身就是一条很强的判据。
        found: List[Tuple[int, int, int, int]] = []
        for sf, mn in ((1.03, 2), (1.05, 3), (1.08, 4), (1.12, 3)):
            for (x, y, bw, bh) in cas.detectMultiScale(
                    gray, scaleFactor=sf, minNeighbors=mn,
                    minSize=(14, 14), maxSize=(int(w * 0.55), int(h * 0.55))):
                found.append((int(x), int(y), int(bw), int(bh)))
        if not found:
            return None

        # 2) 按中心点聚类，同一个脸的多组结果并成一簇
        clusters: List[Dict[str, Any]] = []
        for b in found:
            cx, cy = b[0] + b[2] / 2.0, b[1] + b[3] / 2.0
            for c in clusters:
                if abs(cx - c["cx"]) < b[2] * 0.7 and abs(cy - c["cy"]) < b[3] * 0.7:
                    c["boxes"].append(b)
                    c["cx"] = (c["cx"] * (len(c["boxes"]) - 1) + cx) / len(c["boxes"])
                    c["cy"] = (c["cy"] * (len(c["boxes"]) - 1) + cy) / len(c["boxes"])
                    break
            else:
                clusters.append({"cx": cx, "cy": cy, "boxes": [b]})

        # 3) 每簇过四道闸：投票数、肤色占比、位置偏上、亮度/纹理像脸
        scored: List[Tuple[float, Tuple[int, int, int, int]]] = []
        for c in clusters:
            b = max(c["boxes"], key=lambda t: t[2] * t[3])
            votes = len({(t[0] // 3, t[1] // 3, t[2] // 3) for t in c["boxes"]})
            if votes < 2:
                continue
            if c["cy"] / h > 0.58:          # 脸不会长在画面下半部
                continue
            roi = gray[b[1]:b[1] + b[3], b[0]:b[0] + b[2]]
            if roi.size == 0:
                continue
            mean, std = float(roi.mean()), float(roi.std())
            if mean < 28 or mean > 215 or std < 10:
                continue
            skin = _skin_ratio(img, b)
            if skin < 0.30:                 # 窗户、灯箱、深色标牌都过不了这一关
                continue
            score = votes * skin * (1.3 - c["cy"] / h)
            scored.append((score, b))
        scored.sort(key=lambda t: t[0], reverse=True)
        return [b for _, b in scored[:3]] or None
    except Exception:
        return None


def _symmetry(raw: bytes, w: int, box: Dict[str, int]) -> float:
    """左右对称度 0~1：以框的中线为轴，比对镜像列的灰度剖面。

    人脸有中轴（眼-鼻-口镜像分布），砖墙、管子、手臂没有。
    这是肤色法最有效的一条反误检判据，成本很低。
    """
    x0, y0 = max(0, box["x"]), max(0, box["y"])
    bw, bh = box["w"], box["h"]
    if bw < 8 or bh < 8 or x0 + bw > w:
        return 0.0
    ys = list(range(y0, y0 + bh, max(1, bh // 10)))
    if len(ys) < 3:
        return 0.0
    half = bw // 2
    step = max(1, half // 8)
    diffs: List[float] = []
    for k in range(0, half, step):
        lx, rx = x0 + k, x0 + bw - 1 - k
        if lx < 0 or rx >= w:
            continue
        lv = sum(_gray_at(raw, w, lx, y) for y in ys) / len(ys)
        rv = sum(_gray_at(raw, w, rx, y) for y in ys) / len(ys)
        diffs.append(abs(lv - rv))
    if not diffs:
        return 0.0
    return max(0.0, 1.0 - (sum(diffs) / len(diffs)) / 64.0)


def _detect_skin(frame: Tuple[int, int, bytes]) -> List[Dict[str, Any]]:
    """肤色分割 + 连通域，按几何约束打分挑人脸。零依赖。

    肤色判据用 YCbCr 的经典区间（77<=Cb<=127, 133<=Cr<=173），
    对人脸皮肤在多数光线下都成立；再用「面积比例 + 宽高比 + 填充率 +
    位置偏上」四条几何约束把墙面、手臂、大面积背景筛掉。
    """
    w, h, raw = frame
    total = w * h
    mask = bytearray(total)

    for y in range(h):
        base = y * w * 3
        row = y * w
        for x in range(w):
            i = base + x * 3
            r = raw[i]
            g = raw[i + 1]
            b = raw[i + 2]
            yy = (77 * r + 150 * g + 29 * b) >> 8
            if yy < 60 or yy > 245:
                continue
            cb = 128 + ((-43 * r - 85 * g + 128 * b) >> 8)
            if cb < 77 or cb > 127:
                continue
            cr = 128 + ((128 * r - 107 * g - 21 * b) >> 8)
            if cr < 133 or cr > 173:
                continue
            mask[row + x] = 1

    cands: List[Dict[str, Any]] = []
    for start in range(total):
        if mask[start] != 1:
            continue
        # 迭代式洪水填充（4 邻域），顺手把访问过的点清掉当 visited
        stack = [start]
        mask[start] = 2
        area = 0
        minx, maxx, miny, maxy = w, -1, h, -1
        while stack:
            p = stack.pop()
            area += 1
            py, px = divmod(p, w)
            if px < minx: minx = px
            if px > maxx: maxx = px
            if py < miny: miny = py
            if py > maxy: maxy = py
            if px > 0 and mask[p - 1] == 1:
                mask[p - 1] = 2; stack.append(p - 1)
            if px + 1 < w and mask[p + 1] == 1:
                mask[p + 1] = 2; stack.append(p + 1)
            if py > 0 and mask[p - w] == 1:
                mask[p - w] = 2; stack.append(p - w)
            if py + 1 < h and mask[p + w] == 1:
                mask[p + w] = 2; stack.append(p + w)

        bw = maxx - minx + 1
        bh = maxy - miny + 1
        if bw < 6 or bh < 6:
            continue
        ratio = area / total
        if ratio < AREA_MIN or ratio > AREA_MAX:
            continue
        aspect = bw / bh
        if aspect < ASPECT_MIN or aspect > ASPECT_MAX:
            continue
        fill = area / float(bw * bh)
        if fill < FILL_MIN:
            continue
        if miny > h * 0.75:          # 脸基本不会长在画面最底下
            continue
        sym = _symmetry(raw, w, {"x": minx, "y": miny, "w": bw, "h": bh})
        if sym < SYM_MIN:
            continue
        # 打分：面积适中、接近正方形、填充率高、位置偏上、左右对称
        score = (ratio * (1.0 - abs(aspect - 0.95)) * fill
                 * (1.2 - miny / float(h)) * sym)
        cands.append({"x": minx, "y": miny, "w": bw, "h": bh,
                      "area": area, "symmetry": round(sym, 3), "score": round(score, 6)})

    cands.sort(key=lambda c: c["score"], reverse=True)
    return cands[:3]


def _gray_at(raw: bytes, w: int, x: int, y: int) -> int:
    i = (y * w + x) * 3
    return (77 * raw[i] + 150 * raw[i + 1] + 29 * raw[i + 2]) >> 8


def _descriptor(frame: Tuple[int, int, bytes], box: Dict[str, int]) -> Optional[Dict[str, Any]]:
    """对人脸框算两样东西：9x8 灰度 dHash（结构）+ 4x4x4 RGB 直方图（肤色/光照）。"""
    w, h, raw = frame
    x0 = max(0, box["x"]); y0 = max(0, box["y"])
    x1 = min(w, x0 + box["w"]); y1 = min(h, y0 + box["h"])
    bw, bh = x1 - x0, y1 - y0
    if bw < 6 or bh < 6:
        return None

    gw, gh = 9, 8
    grid = []
    for gy in range(gh):
        sy = y0 + int((gy + 0.5) * bh / gh)
        row = []
        for gx in range(gw):
            sx = x0 + int((gx + 0.5) * bw / gw)
            row.append(_gray_at(raw, w, min(sx, w - 1), min(sy, h - 1)))
        grid.append(row)

    bits = 0
    for gy in range(gh):
        for gx in range(gw - 1):
            bits <<= 1
            if grid[gy][gx] > grid[gy][gx + 1]:
                bits |= 1

    hist = [0] * 64
    n = 0
    for yy in range(y0, y1):
        for xx in range(x0, x1):
            i = (yy * w + xx) * 3
            r, g, b = raw[i] >> 6, raw[i + 1] >> 6, raw[i + 2] >> 6
            hist[(r << 4) | (g << 2) | b] += 1
            n += 1
    if n == 0:
        return None
    maxv = max(hist) or 1
    hist_norm = [round(v / maxv, 4) for v in hist]

    return {"dhash": f"{bits:016x}", "bits": bits, "hist": hist_norm,
            "pixels": n, "w": bw, "h": bh}


def analyze(path: Path) -> Dict[str, Any]:
    """分析一个片段/一张图：找脸 + 算描述子。"""
    # 有 cv2 时用 480 宽：320 下中景人脸只有十几像素，Haar 漏检率高
    has_cv2 = _haar_model() is not None or _yunet((8, 8)) is not None
    frame = grab_frame(path, width=480 if has_cv2 else FRAME_WIDTH)
    if frame is None:
        return {"found": False, "backend": "none", "reason": "读不到首帧"}

    boxes: List[Dict[str, Any]] = []
    backend = "skin-region"

    # 优先级：YuNet（DNN，最稳）→ Haar（自带级联）→ 肤色（零依赖）
    yu = _detect_yunet(frame)
    if yu:
        backend = "yunet"
        boxes = yu
    else:
        haar = _detect_cv2(frame)
        if haar:
            backend = "cv2-haar"
            w, h, _ = frame
            for (x, y, bw, bh) in haar:
                boxes.append({"x": x, "y": y, "w": bw, "h": bh,
                              "score": round((bw * bh) / float(w * h), 5)})
            boxes.sort(key=lambda b: b["score"], reverse=True)
        else:
            boxes = _detect_skin(frame)

    if not boxes:
        return {"found": False, "backend": backend, "reason": "未检出人脸区域"}

    desc = _descriptor(frame, boxes[0])
    if desc is None:
        return {"found": False, "backend": backend, "reason": "人脸区域太小，算不出描述子"}

    w, h, _ = frame
    out = {
        "found": True,
        "backend": backend,
        "box": {k: boxes[0][k] for k in ("x", "y", "w", "h")},
        "boxRatio": round((boxes[0]["w"] * boxes[0]["h"]) / float(w * h), 4),
        "faceCount": len(boxes),
        **desc,
    }

    # SFace 特征（128 维，真 embedding）；拿不到再退回 HOG
    if backend == "yunet" and boxes[0].get("row") is not None:
        emb = _sface_feature(frame, boxes[0]["row"])
        if emb is not None:
            out["_emb"] = emb
            out["backend"] = "yunet-sface"
    if out.get("_emb") is None:
        face = _face_gray(frame, boxes[0])
        hog = _hog(face) if face is not None else None
        if hog is not None:
            out["_hog"] = hog          # 只在本模块内部用于比对，不写进产物
    return out


def distance(a: Dict[str, Any], b: Dict[str, Any]) -> Optional[float]:
    """两张脸的差异，0=极像，1=完全不同。

    三级降级，优先级即精度：SFace embedding（余弦）> HOG > dHash+直方图。
    当前用的是哪一级，看 analyze() 返回的 backend。
    """
    if not a.get("found") or not b.get("found"):
        return None

    ea, eb = a.get("_emb"), b.get("_emb")
    if ea is not None and eb is not None:
        try:
            import numpy as np
            na = float(np.sqrt((ea * ea).sum())) + 1e-6
            nb = float(np.sqrt((eb * eb).sum())) + 1e-6
            cos = float(np.dot(ea, eb) / (na * nb))
            return round(max(0.0, 1.0 - cos), 4)
        except Exception:
            pass

    ha, hb = a.get("_hog"), b.get("_hog")
    if ha is not None and hb is not None:
        try:
            import numpy as np
            na = float(np.sqrt((ha * ha).sum())) + 1e-6
            nb = float(np.sqrt((hb * hb).sum())) + 1e-6
            cos = float(np.dot(ha, hb) / (na * nb))
            return round(max(0.0, 1.0 - cos), 4)
        except Exception:
            pass

    ham = bin(a["bits"] ^ b["bits"]).count("1") / 64.0
    la = sum(abs(x - y) for x, y in zip(a["hist"], b["hist"])) / max(len(a["hist"]), 1)
    return round(0.6 * ham + 0.4 * la, 4)


# 不同比对方式的阈值不能共用：三者尺度完全不同
#   sface  0.55  实测同人同片 0.24、同角色跨镜头生成 0.49、异人 0.93~0.96
#          （0.55 留出「换个镜头脸略变」的余量，又不至于把两个人放过）
#   hog    0.32  实测同人 0.18、异人 0.52~0.60
#   dhash  0.25  即 16/64 比特，整幅画面比，本来就粗
DEFAULT_THRESHOLD = {"sface": 0.55, "hog": 0.32, "dhash": 0.25}


def threshold_for(backend: str) -> float:
    if backend and "sface" in backend:
        return DEFAULT_THRESHOLD["sface"]
    if backend in ("yunet", "cv2-haar", "skin-region"):
        return DEFAULT_THRESHOLD["hog"]
    return DEFAULT_THRESHOLD["dhash"]


def compare(shots: List[Tuple[int, Path]], threshold: Optional[float] = None) -> Dict[str, Any]:
    """逐片段比对，返回每段结果 + 相对基准的漂移清单。

    shots 是 [(镜号, 文件路径)]，镜号由调用方从产物里取，不从文件名猜——
    文件名格式一变（S01_定妆打斗.mp4）就会解析错，那比不判还糟。

    基准取第一个「检出人脸」的片段，而不是第 1 镜：第 1 镜可能是远景或空镜，
    拿它当基准等于用一张没有脸的画面去比，会把后面所有镜头判成漂移。

    threshold 传 None 时按实际用上的后端取默认值——SFace 和 HOG 的数值
    不在一个尺度上，共用一个阈值必然误判。
    """
    results: List[Dict[str, Any]] = []
    base: Optional[Dict[str, Any]] = None
    base_no = 0
    drifted: List[int] = []
    missing_face: List[int] = []
    distances: List[float] = []

    analyzed = [(no, analyze(p)) for no, p in shots]
    backend = next((g.get("backend") for _, g in analyzed
                    if g.get("backend") not in (None, "none", "skin-region")), "skin-region")
    if threshold is None:
        threshold = threshold_for(backend)

    for no, got in analyzed:
        row: Dict[str, Any] = {"shotNo": no, "found": bool(got.get("found")),
                               "backend": got.get("backend"), "reason": got.get("reason", "")}
        if not got.get("found"):
            missing_face.append(no)
            row.update({"distance": None, "verdict": "未检出人脸"})
            results.append(row)
            continue

        row.update({"box": got.get("box"), "dhash": got.get("dhash"),
                    "faceCount": got.get("faceCount")})
        if base is None:
            base, base_no = got, no
            row.update({"distance": 0.0, "verdict": "基准"})
        else:
            d = distance(base, got)
            row["distance"] = d
            if d is None:
                row["verdict"] = "无法比对"
            else:
                distances.append(d)
                if d > threshold:
                    drifted.append(no)
                    row["verdict"] = "偏离基准"
                else:
                    row["verdict"] = "接近基准"
        results.append(row)

    return {
        "items": results,
        "backend": backend,
        "baselineShot": base_no,
        "drifted": drifted,
        "faceMissing": missing_face,
        "maxDistance": threshold,
        "avgDistance": round(sum(distances) / len(distances), 3) if distances else None,
    }
