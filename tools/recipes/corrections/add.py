"""目視確認の結果を manual.json に記録する。

使い方:
  python3 tools/recipes/corrections/add.py ID "OL-008x4 OL-020x1 ..." [--partner NUM] [--note TEXT]
  python3 tools/recipes/corrections/add.py ID --verified [--note TEXT]   # 今のデータで正しいと確認
  python3 tools/recipes/corrections/add.py ID --drop --note TEXT          # データが無い（エラーページ等）
番号は card_map.json と照合し、無い番号は警告する。小文字は大文字にそろえる。
"""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import common  # noqa: E402
MANUAL = common.MANUAL
cm = json.load(open(common.CARD_MAP, encoding="utf-8"))
ap = argparse.ArgumentParser()
ap.add_argument("id")
ap.add_argument("cards", nargs="?")
ap.add_argument("--partner")
ap.add_argument("--note")
ap.add_argument("--verified", action="store_true")
ap.add_argument("--drop", action="store_true")
a = ap.parse_args()
data = json.load(open(MANUAL, encoding="utf-8")) if os.path.exists(MANUAL) else {}
entry = {}
if a.drop:
    entry = {"drop": True}
elif a.verified:
    entry = {"verified": True}
else:
    cards = []
    for tok in a.cards.split():
        num, cnt = tok.rsplit("x", 1)
        num = num.upper().replace("_", " ")
        if num not in cm:
            dual = [k for k in cm if k.startswith(num + " ") or k.endswith(" " + num)]
            if len(dual) == 1:
                num = dual[0]
        if num not in cm:
            print(f"  WARNING: {num} は card_map に無い")
        cards.append({"number": num, "count": int(cnt)})
    entry = {"cards": cards, "partner": (a.partner or cards[0]["number"]).upper()}
    print(f"  {a.id}: {len(cards)}種 {sum(c['count'] for c in cards)}枚 partner={entry['partner']}")
if a.note:
    entry["note"] = a.note
data[a.id] = entry
json.dump(data, open(MANUAL, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"  saved ({len(data)} entries)")
