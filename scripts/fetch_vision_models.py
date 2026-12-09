"""下载人脸检测/识别模型（不进 git，按需拉取）。

为什么要有这个脚本：
    YuNet 检测模型 232KB、SFace 识别模型 38MB。38MB 进仓库不合适，
    而 raw.githubusercontent.com 下到的是 Git LFS 指针（131 字节），
    必须走 media.githubusercontent.com 才拿到本体。

用法：
    python scripts/fetch_vision_models.py                     # 直连（海外网络）
    python scripts/fetch_vision_models.py -x 127.0.0.1:7897   # 走本地代理

模型来源：opencv/opencv_zoo
    face_detection_yunet/face_detection_yunet_2023mar.onnx
    face_recognition_sface/face_recognition_sface_2021dec.onnx
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "models" / "vision"

MODELS = [
    ("yunet.onnx",
     "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/"
     "models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
     200_000),
    ("sface.onnx",
     "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/"
     "models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
     30_000_000),
]


def fetch(name: str, url: str, min_size: int, proxy: str) -> bool:
    out = DEST / name
    if out.exists() and out.stat().st_size >= min_size:
        print(f"  skip {name}（已存在 {out.stat().st_size} 字节）")
        return True

    cmd = ["curl", "-sSL", "--max-time", "300", "-o", str(out), url]
    if proxy:
        cmd[1:1] = ["-x", proxy]
    # 清掉环境里的代理变量，否则显式 -x 会被 https_proxy 覆盖
    env = {k: v for k, v in os.environ.items()
           if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}
    subprocess.run(cmd, env=env, timeout=330)

    if not out.exists():
        print(f"  FAIL {name}：没有下到文件")
        return False
    size = out.stat().st_size
    if size < min_size:
        head = out.read_bytes()[:40]
        out.unlink(missing_ok=True)
        print(f"  FAIL {name}：只有 {size} 字节，疑似 LFS 指针（{head[:30]!r}）")
        print("        → 确认走的是 media.githubusercontent.com，不是 raw")
        return False
    print(f"  OK   {name}（{size/1024/1024:.1f} MB）")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-x", "--proxy", default="", help="http://127.0.0.1:7897 这样的本地代理")
    args = ap.parse_args()

    DEST.mkdir(parents=True, exist_ok=True)
    print(f"目标目录：{DEST}")
    ok = all([fetch(n, u, s, args.proxy) for n, u, s in MODELS])
    if not ok:
        print("\n有模型没下成。缺模型时程序不会崩：facecheck 会依次降级到 "
              "Haar / HOG / 整幅画面 dHash，并在产物 backend 里如实声明。")
        return 1
    print("\n完成。验证：python -c \"import sys;sys.path.insert(0,'backend/python/agent_runtime');"
          "from agents import facecheck;print(facecheck.analyze(__import__('pathlib').Path('x.jpg')))\"")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
