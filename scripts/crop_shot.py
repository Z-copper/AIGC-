"""把整页截图里的角色设定区裁出来放大，用于人工核对图片有没有变形。"""
from PIL import Image

SRC = "E:/AIGC漫剧自动化/.tmp/shots/story-cast2.png"
OUT = "E:/AIGC漫剧自动化/.tmp/shots/cast-zoom.png"

im = Image.open(SRC)
w, h = im.size
print("size", im.size)
box = (int(w * 0.28), int(h * 0.685), int(w * 0.80), int(h * 0.915))
crop = im.crop(box)
crop = crop.resize((int(crop.width * 1.5), int(crop.height * 1.5)), Image.LANCZOS)
crop.save(OUT)
print("saved", OUT, crop.size)
