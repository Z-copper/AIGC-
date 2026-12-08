"""把 ImageGen 产出的定妆图按角色锚点改名，落成 CastService 认的 <anchor>_<view>.png。

命名约定是接口的一部分，改这里要同步 CastService.readCastImages。
"""
import pathlib
import shutil

BASE = pathlib.Path("E:/AIGC漫剧自动化/.artifacts/R20261209-0004/cast")
MAPPING = {
    "快递员": "CHR-01_front.png",
    "55岁": "CHR-02_front.png",
    "45岁": "CHR-03_front.png",
    "医生": "CHR-04_front.png",
    "小女孩": "CHR-05_front.png",
}

done = []
for f in sorted(BASE.glob("*.png")):
    if f.name.startswith("CHR-"):
        continue
    for key, target in MAPPING.items():
        if key in f.name and not (BASE / target).exists():
            shutil.move(str(f), str(BASE / target))
            done.append((f.name[:26], target))
            break

for src, dst in sorted(done, key=lambda x: x[1]):
    print(f"{src:28s} -> {dst}")

left = [f.name for f in BASE.glob("*.png") if not f.name.startswith("CHR-")]
print("未改名:", left or "无")
print("最终:", sorted(f.name for f in BASE.glob("*.png")))
