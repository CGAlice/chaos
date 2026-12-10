"""要確認デッキの目視確認用画像を作る。

各デッキについて、元画像から「番号の列」と「枚数の列」だけを切り出して横に並べた画像を
develop/review/crops/<id>.png に保存し、一覧を develop/review/queue.json に書く。
OCR でデッキが見つからなかったページは、ページ全体を縦に分割した画像を pages/ に保存する。

使い方: python3 develop/review/make_crops.py
"""
import collections
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = os.path.dirname(HERE)
sys.path.insert(0, DEV)
from ocr_recipes_v2 import RECIPE_DIR, read_image  # noqa: E402

MERGED = os.path.join(DEV, "out", "recipes_merged.json")
CROPS = os.path.join(HERE, "crops")
PAGES = os.path.join(HERE, "pages")
QUEUE = os.path.join(HERE, "queue.json")


def img_name(r):
    return "-recipe-" + re.sub(r"^-recipe-", "", r["source_file"]).replace(".png", "") + ".png"


def overlap(a, b):
    sa, sb = {c["number"] for c in a}, {c["number"] for c in b}
    return len(sa & sb) / max(1, len(sa | sb))


def crop_deck(im: Image.Image, reg: dict) -> Image.Image:
    y0, nx0 = reg["y0"], max(0, reg["nx0"])
    y1 = min(im.height, reg["y1"] + 220)  # 最後の行の取りこぼしに備えて下に広げる
    parts = [im.crop((nx0, y0, nx0 + 230, y1))]
    if reg.get("count_col"):
        cc = reg["count_col"]
        parts.append(im.crop((cc - 35, y0, cc + 50, y1)))
    w = sum(p.width for p in parts) + 10 * (len(parts) - 1)
    out = Image.new("RGB", (w, y1 - y0), "white")
    x = 0
    for p in parts:
        out.paste(p, (x, 0))
        x += p.width + 10
    return out


def work(args):
    page, recs = args
    path = os.path.join(RECIPE_DIR, page)
    im = Image.open(path).convert("RGB")
    decks = read_image(path)
    items = []
    used = set()
    for r in recs:
        cand = sorted(((overlap(r["cards"], d["cards"]), j) for j, d in enumerate(decks) if j not in used), reverse=True)
        if cand and (cand[0][0] >= 0.3 or r["id"].split("_ocr")[-1].isdigit() and "_ocr" in r["id"]):
            j = cand[0][1]
            used.add(j)
            out = os.path.join(CROPS, f"{r['id']}.png".replace("/", "_"))
            crop_deck(im, decks[j]["region"]).save(out)
            items.append({"id": r["id"], "page": page, "crop": os.path.relpath(out, HERE),
                          "ocr": decks[j]["cards"], "reason": r["needs_review"], "region": decks[j]["region"]})
        else:
            items.append({"id": r["id"], "page": page, "crop": None, "ocr": r["cards"], "reason": r["needs_review"]})
    # デッキ位置がわからないものがあればページ全体を分割保存
    if any(i["crop"] is None for i in items):
        w, h = im.size
        step = 1400
        for k, y in enumerate(range(0, h, step)):
            im.crop((0, y, w, min(h, y + step))).save(os.path.join(PAGES, f"{page[:-4]}_{k:02d}.png"))
    return items


def main():
    os.makedirs(CROPS, exist_ok=True)
    os.makedirs(PAGES, exist_ok=True)
    merged = json.load(open(MERGED, encoding="utf-8"))
    by_page = collections.defaultdict(list)
    for r in merged:
        if r.get("needs_review") and r["needs_review"] != "html_and_ocr_differ":
            by_page[img_name(r)].append(r)
    queue = []
    with ProcessPoolExecutor() as ex:
        for i, items in enumerate(ex.map(work, sorted(by_page.items())), 1):
            queue.extend(items)
            if i % 25 == 0:
                print(f"{i}/{len(by_page)} pages", flush=True)
    with open(QUEUE, "w", encoding="utf-8") as f:
        json.dump(queue, f, ensure_ascii=False, indent=1)
    print(f"queue: {len(queue)} decks, with crop: {sum(1 for q in queue if q['crop'])}")


if __name__ == "__main__":
    main()
