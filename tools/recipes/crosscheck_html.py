"""HTML由来のレシピ（手修正なし）を、スクリーンショットの OCR 結果と突き合わせる。

HTML 取り込みの行ずれは合計60枚のまま起きることがあり、validate_recipes.py では見つからない。
OCR と内容が食い違うものを一覧にするので、画像を見て必要なら corrections/add.py で直す。
（食い違いの大半は OCR 側の読み違い: 8↔5、T↔1、QC↔DC など）

使い方:
  python3 tools/recipes/ocr_recipes.py run          # 先に OCR（tools/out/recipes_ocr.json）
  python3 tools/recipes/crosscheck_html.py          # 結果を tools/out/crosscheck_html.json に保存
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import common  # noqa: E402
from merge_recipes import overlap, same, stem  # noqa: E402
from validate_recipes import load_card_map, validate  # noqa: E402

OUT = str(common.OUT_DIR / "crosscheck_html.json")


def counts(cards):
    c = collections.Counter()
    for x in cards:
        c[x["number"]] += x["count"]
    return c


def main():
    cm = load_card_map()
    recipes = json.load(open(common.RECIPES, encoding="utf-8"))
    manual = json.load(open(common.MANUAL, encoding="utf-8"))
    ocr = json.load(open(common.OUT_DIR / "recipes_ocr.json", encoding="utf-8"))
    ocr_by_page = {stem(k): v["decks"] for k, v in ocr.items()}
    by_page = collections.defaultdict(list)
    for r in recipes:
        by_page[stem(r["source_file"])].append(r)

    stats, out = collections.Counter(), []
    for page, olds in by_page.items():
        decks = ocr_by_page.get(page, [])
        pairs = sorted(((overlap(o["cards"], d["cards"]), i, j)
                        for i, o in enumerate(olds) for j, d in enumerate(decks)), reverse=True)
        used_o, used_d, match = set(), set(), {}
        for score, i, j in pairs:
            if score < 0.3 or i in used_o or j in used_d:
                continue
            used_o.add(i); used_d.add(j); match[i] = j
        for i, o in enumerate(olds):
            if not o.get("source_url"):
                continue
            if o["id"] in manual:
                stats["manual"] += 1
                continue
            if i not in match:
                stats["no_ocr_match"] += 1
                out.append({"id": o["id"], "page": page, "kind": "no_match"})
                continue
            d = decks[match[i]]
            if same(o["cards"], d["cards"]):
                stats["same"] += 1
                continue
            a, b = counts(o["cards"]), counts(d["cards"])
            diff = {k: [a.get(k, 0), b.get(k, 0)] for k in set(a) | set(b) if a.get(k, 0) != b.get(k, 0)}
            stats["diff"] += 1
            out.append({"id": o["id"], "page": page, "kind": "diff", "html_ok": not validate(o, cm),
                        "ocr_ok": not validate(d, cm), "diff": diff, "ocr": d})
    print(dict(stats))
    common.OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"保存: {OUT}")


if __name__ == "__main__":
    main()
