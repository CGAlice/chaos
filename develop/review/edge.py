"""番号列と、ページ右端の枚数列を並べて切り出す（古い形式で枚数が右端にあるページ用）。
使い方: python3 edge.py i[,j...]   環境変数 RX=右端の切り出し開始x (既定 width-120)"""
import json, os, sys
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from ocr_recipes_v2 import RECIPE_DIR
q = [x for x in json.load(open(os.path.join(HERE, os.environ.get("QUEUE", "queue_todo.json")))) if x["crop"]]
outs = []
for i in map(int, sys.argv[1].split(",")):
    x = q[i]; r = x["region"]
    im = Image.open(os.path.join(RECIPE_DIR, x["page"])).convert("RGB")
    y0, y1 = max(0, r["y0"] - int(os.environ.get("UP", "60"))), min(im.height, r["y1"] + 200)
    rx = int(os.environ.get("RX", im.width - 120))
    a = im.crop((max(0, r["nx0"] - 10), y0, r["nx0"] + 240, y1)); b = im.crop((rx, y0, min(im.width, rx + 110), y1))
    c = Image.new("RGB", (a.width + b.width + 10, a.height), "white"); c.paste(a, (0, 0)); c.paste(b, (a.width + 10, 0))
    outs.append(c); print(i, x["id"], x["page"])
W = sum(o.width for o in outs) + 20 * len(outs); H = max(o.height for o in outs)
out = Image.new("RGB", (W, H), "white"); x0 = 0
for o in outs: out.paste(o, (x0, 0)); x0 += o.width + 20
out.save("/tmp/claude-0/s/898246544464/scratchpad/edge.png")
