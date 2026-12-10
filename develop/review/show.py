"""queue.json の i 番目から n 件の切り出し画像を横に並べて batch.png に保存し、OCR の推定を表示する。"""
import json, sys, os
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
q = [x for x in json.load(open(os.path.join(HERE, os.environ.get("QUEUE", "queue.json")))) if x["crop"]]
i, n = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 3
ims = []
for k, x in enumerate(q[i:i + n]):
    up = int(os.environ.get("UP", "0"))
    if up and x.get("region"):
        # 上の行が切れている場合: 元画像から上に広げて切り直す
        sys.path.insert(0, os.path.dirname(HERE))
        from make_crops import crop_deck
        from ocr_recipes_v2 import RECIPE_DIR
        reg = dict(x["region"], y0=max(0, x["region"]["y0"] - up), y1=x["region"]["y1"] + int(os.environ.get("DOWN", "0")))
        im = crop_deck(Image.open(os.path.join(RECIPE_DIR, x["page"])).convert("RGB"), reg)
    else:
        im = Image.open(os.path.join(HERE, x["crop"]))
    canvas = Image.new("RGB", (im.width, im.height + 24), "white")
    canvas.paste(im, (0, 24))
    ImageDraw.Draw(canvas).text((4, 4), f"[{i + k}] {x['id']}", fill="red")
    ims.append(canvas)
    print(f"[{i + k}] {x['id']} ({x['reason']}) total={sum(c['count'] for c in x['ocr'])}")
    print("   " + " ".join(f"{c['number']}x{c['count']}" for c in x["ocr"]))
W = sum(m.width for m in ims) + 20 * (len(ims) - 1)
H = max(m.height for m in ims)
out = Image.new("RGB", (W, H), "white")
x0 = 0
for m in ims:
    out.paste(m, (x0, 0)); x0 += m.width + 20
out.save(sys.argv[3] if len(sys.argv) > 3 else "/tmp/claude-0/s/898246544464/scratchpad/batch.png")
print(f"of {len(q)}  size {out.size}")
