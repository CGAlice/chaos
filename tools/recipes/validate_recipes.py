"""recipes.json の各デッキを検証し、統計とNGリストを出力する。

チェック内容:
  total_not_60    合計が60枚でない
  no_partner      パートナー(BPR/パートナー表記)が特定できない
  unknown_card    card_map.json に存在しないカード番号
  bad_count       1枚あたりの枚数が1〜4の範囲外
  dup_entry       同じカード番号が複数行に分かれている（OCR/パースずれの兆候）

使い方:
  python3 tools/recipes/validate_recipes.py                 # 統計を表示
  python3 tools/recipes/validate_recipes.py --json out.json # 結果をJSONで保存
  python3 tools/recipes/validate_recipes.py --recipes path  # 別ファイルを検証
"""

import sys
import argparse
import collections
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common  # noqa: E402

DEFAULT_RECIPES = str(common.RECIPES)
CARD_MAP = str(common.CARD_MAP)


def load_card_map(path: str = CARD_MAP) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def validate(recipe: dict, card_map: dict) -> list[str]:
    issues = []
    cards = recipe.get("cards", [])
    total = sum(c.get("count", 0) for c in cards)
    if total != 60:
        issues.append("total_not_60")
    if not recipe.get("partner"):
        issues.append("no_partner")
    if any(c["number"] not in card_map for c in cards):
        issues.append("unknown_card")
    if any(not (1 <= c.get("count", 0) <= 4) for c in cards):
        issues.append("bad_count")
    nums = collections.Counter(c["number"] for c in cards)
    if any(v > 1 for v in nums.values()):
        issues.append("dup_entry")
    return issues


def warnings_of(recipe: dict, card_map: dict) -> list[str]:
    """参考情報: カード種別が全部わかる場合だけ、メイン50枚/エクストラ10枚の内訳を確認する。"""
    cards = recipe.get("cards", [])
    types = [card_map.get(c["number"], {}).get("type") for c in cards]
    if not cards or any(t is None for t in types):
        return []
    ex = sum(c["count"] for c, t in zip(cards, types) if t == "extra")
    return [] if ex == 10 else ["split_not_50_10"]


def method_of(recipe: dict) -> str:
    if recipe.get("method"):
        return recipe["method"]
    return "html" if recipe.get("source_url") else "image_ocr"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recipes", default=DEFAULT_RECIPES)
    ap.add_argument("--json", help="結果(id→issues)の保存先")
    args = ap.parse_args()

    with open(args.recipes, encoding="utf-8") as f:
        recipes = json.load(f)
    card_map = load_card_map()

    results = {}
    by_method = collections.defaultdict(collections.Counter)
    for r in recipes:
        issues = validate(r, card_map)
        results[r["id"]] = issues
        m = method_of(r)
        by_method[m]["total"] += 1
        by_method[m]["ok" if not issues else "ng"] += 1
        for i in issues:
            by_method[m][i] += 1

    print(f"レシピ総数: {len(recipes)}")
    print(f"検証OK: {sum(1 for v in results.values() if not v)}")
    for m, c in sorted(by_method.items()):
        print(f"\n[{m}] {c['total']}件  OK {c['ok']} / NG {c['ng']}")
        for k in ("total_not_60", "no_partner", "unknown_card", "bad_count", "dup_entry"):
            if c[k]:
                print(f"  {k}: {c[k]}")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=1)
        print(f"\n保存: {args.json}")


if __name__ == "__main__":
    main()
