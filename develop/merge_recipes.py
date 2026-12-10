"""OCR v2 の結果 (develop/out/recipes_ocr_v2.json) を既存の recipes.json に統合する。

方針（1画像 = 1ページ = 複数デッキ）:
  - 既存レシピと OCR デッキを、カード番号の重なりで1対1に対応付ける
  - 既存が検証OK で OCR と一致      → そのまま (crosschecked=True)
  - 既存が検証NG で OCR が検証OK    → OCR で置き換え
  - 両方検証OKなのに内容が違う       → 既存を残し needs_review
  - 両方NG                           → NG の少ない方を採用し needs_review
  - 対応する既存が無い OCR デッキ     → 新規レシピとして追加
出力は develop/out/recipes_merged.json と develop/out/merge_report.md。
chaos-sim/recipes.json は --apply を付けたときだけ上書きする。
"""

import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_recipes import load_card_map, validate, warnings_of  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECIPES = os.path.join(ROOT, "chaos-sim", "recipes.json")
OCR = os.path.join(ROOT, "develop", "out", "recipes_ocr_v2.json")
OUT = os.path.join(ROOT, "develop", "out", "recipes_merged.json")
REPORT = os.path.join(ROOT, "develop", "out", "merge_report.md")
MANUAL = os.path.join(ROOT, "develop", "review", "manual.json")
HTML_FIX = os.path.join(ROOT, "develop", "out", "html_shift_fixed.json")
RAW = "https://raw.githubusercontent.com/CGAlice/chaos/master/shots/recipe/"


def stem(s: str) -> str:
    return re.sub(r"^-recipe-", "", s or "").replace(".png", "")


def same(a: list[dict], b: list[dict]) -> bool:
    def key(cards):
        c = collections.Counter()
        for x in cards:
            c[x["number"]] += x["count"]
        return c
    return key(a) == key(b)


def overlap(a: list[dict], b: list[dict]) -> float:
    sa, sb = {c["number"] for c in a}, {c["number"] for c in b}
    return len(sa & sb) / max(1, len(sa | sb))


def main(apply: bool):
    card_map = load_card_map()
    with open(RECIPES, encoding="utf-8") as f:
        recipes = json.load(f)
    with open(OCR, encoding="utf-8") as f:
        ocr = json.load(f)

    html_fix = json.load(open(HTML_FIX, encoding="utf-8")) if os.path.exists(HTML_FIX) else {}
    by_page = collections.defaultdict(list)
    for r in recipes:
        by_page[stem(r["source_file"])].append(r)
    ocr_by_page = {stem(k): v["decks"] for k, v in ocr.items()}

    stats = collections.Counter()
    review = []
    out = []
    for page in sorted(set(by_page) | set(ocr_by_page)):
        olds, decks = by_page.get(page, []), ocr_by_page.get(page, [])
        fixed_olds = []
        for o in olds:
            if o["id"] in html_fix:  # 旧HTMLパーサーのずれを復元したもの
                f = html_fix[o["id"]]
                o = dict(o, cards=f["cards"], partner=f["partner"], total=sum(c["count"] for c in f["cards"]), method="html_shiftfix")
                stats["html_shift_fixed"] += 1
            fixed_olds.append(o)
        olds = fixed_olds
        # 対応付け: 重なりの大きい順に貪欲に
        pairs = sorted(((overlap(o["cards"], d["cards"]), i, j) for i, o in enumerate(olds) for j, d in enumerate(decks)), reverse=True)
        used_o, used_d, match = set(), set(), {}
        for score, i, j in pairs:
            if score < 0.3 or i in used_o or j in used_d:
                continue
            used_o.add(i); used_d.add(j); match[i] = j

        for i, old in enumerate(olds):
            r = dict(old)
            r.pop("flags", None)
            old_issues = validate(r, card_map)
            if r.get("method") == "html_shiftfix":
                # 復元したHTMLは元の表どおり。重複行・card_map 未収録は誤りではない
                old_issues = [x for x in old_issues if x not in ("dup_entry", "unknown_card")]
            r.setdefault("method", "html" if r.get("source_url") else "image_ocr")
            if i in match:
                d = decks[match[i]]
                new = dict(r, cards=d["cards"], partner=d["partner"], total=d["total"], method="image_ocr_v2")
                new_issues = validate(new, card_map)
                if not old_issues and same(r["cards"], d["cards"]):
                    r["crosschecked"] = True
                    stats["kept_crosschecked"] += 1
                elif not new_issues and old_issues:
                    r = new
                    stats["replaced_by_ocr"] += 1
                elif not new_issues and not old_issues:
                    # HTMLを採用（照合では食い違いの大半がOCR側の数字の読み違いだった）
                    r["ocr_disagrees"] = True
                    stats["conflict_html_kept"] += 1
                else:
                    if len(new_issues) < len(old_issues):
                        r = new
                    r["needs_review"] = "both_invalid"
                    stats["both_invalid"] += 1
            else:
                if old_issues and r["method"] == "image_ocr" and decks:
                    # 旧OCRの断片的なレコード。同じページの実際のデッキは新OCRで取れているので除外
                    stats["dropped_old_ocr_fragment"] += 1
                    continue
                stats["kept_old_valid" if not old_issues else "unmatched_invalid"] += 1
                if old_issues:
                    r["needs_review"] = "no_ocr_match"
            out.append(r)

        template = olds[0] if olds else {
            "year": int(m.group(1)) if (m := re.search(r"(20\d\d)", page)) else None,
            "event_type": "その他", "location": "", "source_file": f"-recipe-{page}.png",
            "source_img": f"{RAW}-recipe-{page}.png",
        }
        for j, d in enumerate(decks):
            if j in used_d:
                continue
            n = len(olds) + sum(1 for k in range(j) if k not in used_d) + 1
            r = {k: v for k, v in template.items() if k not in ("flags", "source_url", "crosschecked", "needs_review")}
            r.update(id=f"{page}_ocr{n}", rank=n, cards=d["cards"], partner=d["partner"], total=d["total"], method="image_ocr_v2")
            if validate(r, card_map):
                r["needs_review"] = "new_deck_invalid"
            stats["added"] += 1
            out.append(r)

    # 目視確認の結果（最優先）: {id: {"cards": [...], "partner": "..."} | {"drop": true, "note": "..."}}
    manual = json.load(open(MANUAL, encoding="utf-8")) if os.path.exists(MANUAL) else {}
    if manual:
        kept = []
        for r in out:
            m = manual.get(r["id"])
            if m and m.get("drop"):
                stats["manual_dropped"] += 1
                continue
            if m and m.get("cards"):
                r = dict(r, cards=m["cards"], total=sum(c["count"] for c in m["cards"]),
                         partner=m.get("partner") or r.get("partner") or m["cards"][0]["number"], method="manual")
                r.pop("needs_review", None)
                if m.get("note"):
                    r["note"] = m["note"]
                stats["manual_fixed"] += 1
            elif m and m.get("verified"):
                r.pop("needs_review", None)
                r["note"] = m.get("note", "目視確認済み")
                stats["manual_verified"] += 1
            kept.append(r)
        out = kept

    for r in out:
        r["issues"] = validate(r, card_map)
        r["warnings"] = warnings_of(r, card_map)
        r["validated"] = not r["issues"]
        # 既存UI (recipe.html) 向けのフラグ
        flags = []
        if r["total"] < 60: flags.append("incomplete")
        if r["total"] > 60: flags.append("over")
        if r.get("needs_review"): flags.append("needs_review")
        if flags: r["flags"] = flags
        else: r.pop("flags", None)
        if r.get("needs_review"):
            review.append(r)
        if r.get("method") == "manual" and r["issues"]:
            r["note"] = (r.get("note", "") + " 元の表どおり（60枚でない等）").strip()

    ok = sum(r["validated"] for r in out)
    lines = [
        "# デッキレシピ統合レポート", "",
        f"- 統合前: {len(recipes)}件 / 検証OK {sum(not validate(r, card_map) for r in recipes)}件",
        f"- 統合後: {len(out)}件 / 検証OK {ok}件 / 要確認 {len(review)}件", "",
        "| 処理 | 件数 |", "|---|---|",
    ] + [f"| {k} | {v} |" for k, v in stats.most_common()] + [
        "", "## 要確認リスト", "", "| id | 理由 | 合計 | 問題 | 画像 |", "|---|---|---|---|---|",
    ] + [f"| {r['id']} | {r['needs_review']} | {r['total']} | {','.join(r['issues'])} | [img]({r.get('source_img','')}) |" for r in review]
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("\n".join(lines[:12 + len(stats)]))
    if apply:
        keep = ("id", "source_file", "source_url", "year", "event_type", "location",
                "rank", "partner", "cards", "total", "source_img")
        slim = [{k: r[k] for k in keep if k in r} for r in out]
        with open(RECIPES, "w", encoding="utf-8") as f:
            json.dump(slim, f, ensure_ascii=False, separators=(",", ":"))
        print(f"上書き: {RECIPES}")


if __name__ == "__main__":
    main("--apply" in sys.argv)
