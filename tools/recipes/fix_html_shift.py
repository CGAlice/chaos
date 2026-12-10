"""旧 scrape_wayback.py の「ずれ」を、元のHTMLなしで手元のデータから復元する。

旧パーサーは、ページ内の cardno リンクを全部（文章中のリンク k 個 + 表の n 行）並べ、
表の枚数の並び C[0..] を先頭から順に組み合わせていた（足りない分は1枚扱い）。
そのため本来のデッキは「番号の k 番目以降」と「枚数の先頭 n 個」の組み合わせになる:
    cards = zip(numbers[k:], counts[:n])   (n = 件数 - k)
k を順に試し、合計60枚・番号がすべて card_map にある・同じ番号が重複しない組み合わせが
1通りに決まるものだけを採用する。

使い方: python3 tools/recipes/fix_html_shift.py  → tools/out/html_shift_fixed.json
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import common  # noqa: E402
from validate_recipes import load_card_map, validate  # noqa: E402

OUT = str(common.OUT_DIR / "html_shift_fixed.json")


def candidates(cards, cm):
    nums = [c["number"] for c in cards]
    cnts = [c["count"] for c in cards]
    out = []
    for k in range(1, len(cards) - 7):
        n = len(cards) - k
        fixed = [{"number": nums[k + i], "count": cnts[i]} for i in range(n)]
        rec = {"cards": fixed, "partner": fixed[0]["number"]}
        if not validate(rec, cm):
            out.append((k, fixed))
    return out


def loose_candidates(cards):
    nums = [c["number"] for c in cards]
    cnts = [c["count"] for c in cards]
    out = []
    for k in range(1, len(cards) - 7):
        n = len(cards) - k
        fixed = [{"number": nums[k + i], "count": cnts[i]} for i in range(n)]
        if sum(c["count"] for c in fixed) == 60:
            out.append((k, fixed))
    return out


def main():
    cm = load_card_map()
    recipes = json.load(open(common.RECIPES, encoding="utf-8"))
    fixed, stats = {}, collections.Counter()
    for r in recipes:
        if not r.get("source_url") or not validate(r, cm):
            continue
        stats["html_invalid"] += 1
        c = candidates(r["cards"], cm)
        if not c:
            # 同じ番号が2行（GR版パートナーなど）や card_map 未収録の番号がある場合:
            # 合計60枚になる k が1通りだけなら採用する
            c = loose_candidates(r["cards"])
            if len(c) == 1:
                stats["fixed_loose"] += 1
        if len(c) == 1:
            k, cards = c[0]
            fixed[r["id"]] = {"cards": cards, "partner": cards[0]["number"], "shift": k}
            stats["fixed"] += 1
        else:
            stats[f"candidates_{min(len(c), 2)}"] += 1
    common.OUT_DIR.mkdir(parents=True, exist_ok=True)
    json.dump(fixed, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(dict(stats))


if __name__ == "__main__":
    main()
