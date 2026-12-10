"""HTML由来で検証OKのレシピを正解として、OCR v2 の精度を測る。

使い方: python3 develop/bench_ocr.py [ページ数(既定40)]
環境変数 OCR_NUM_SRC=gray で番号列を濃淡画像から読む設定を試せる。
"""
import collections
import json
import os
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ocr_recipes_v2 import RECIPE_DIR, read_image  # noqa: E402
from validate_recipes import load_card_map, validate  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def key(cards):
    c = collections.Counter()
    for x in cards:
        c[x["number"].split()[0]] += x["count"]  # HTMLの二重番号 "NP-471 SA-001" は先頭だけ
    return c


def main(n):
    cm = load_card_map()
    recipes = json.load(open(os.path.join(ROOT, "chaos-sim", "recipes.json"), encoding="utf-8"))
    truth = collections.defaultdict(list)
    for r in recipes:
        if r.get("source_url") and not validate(r, cm):
            truth[f"-recipe-{r['source_file']}.png"].append(key(r["cards"]))
    pages = sorted(p for p in truth if os.path.exists(os.path.join(RECIPE_DIR, p)))
    random.Random(0).shuffle(pages)
    pages = pages[:n]
    stats = collections.Counter()
    with ProcessPoolExecutor() as ex:
        for page, decks in zip(pages, ex.map(read_image, [os.path.join(RECIPE_DIR, p) for p in pages])):
            got = [key(d["cards"]) for d in decks]
            for t in truth[page]:
                stats["truth_decks"] += 1
                best = max(got, key=lambda g: sum((g & t).values()), default=collections.Counter())
                if best == t:
                    stats["exact"] += 1
                else:
                    miss, extra = t - best, best - t
                    mn, en = set(miss), set(extra)
                    if not best:
                        stats["err_deck_not_found"] += 1
                    elif mn and en and len(mn) == len(en):
                        stats["err_number_misread"] += 1
                    elif mn - en and not en:
                        stats["err_row_missing"] += 1
                    elif mn == en:
                        stats["err_count"] += 1
                    else:
                        stats["err_mixed"] += 1
                    if os.environ.get("BENCH_SHOW"):
                        print(page, "missing", dict(miss), "extra", dict(extra))
                stats["cards_total"] += sum(t.values())
                stats["cards_correct"] += sum((best & t).values())
    print(dict(stats))
    print(f"デッキ完全一致: {stats['exact']}/{stats['truth_decks']} = {stats['exact']/max(1,stats['truth_decks']):.1%}")
    print(f"カード単位一致: {stats['cards_correct']/max(1,stats['cards_total']):.2%}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 40)
