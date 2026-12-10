"""queue の i 番目のデッキを、番号から右に広い範囲で切り出す（枚数列の位置がずれている場合用）。"""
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
    up = int(os.environ.get("UP", "60"))
    c = im.crop((max(0, r["nx0"] - 10), max(0, r["y0"] - up), min(im.width, r["nx0"] + int(os.environ.get("W", "760"))), min(im.height, r["y1"] + 200)))
    outs.append(c); print(i, x["id"], x["page"], c.size)
W = max(o.width for o in outs); H = sum(o.height for o in outs) + 20 * len(outs)
if len(outs) > 1 and H > 1500:
    W = sum(o.width for o in outs) + 20 * len(outs); H = max(o.height for o in outs)
    out = Image.new("RGB", (W, H), "white"); x0 = 0
    for o in outs: out.paste(o, (x0, 0)); x0 += o.width + 20
else:
    out = Image.new("RGB", (W, H), "white"); y0 = 0
    for o in outs: out.paste(o, (0, y0)); y0 += o.height + 20
out.save("/tmp/claude-0/s/898246544464/scratchpad/wide.png")
