"""Wayback Machine のデッキレシピHTMLから、表の行単位でカードを抽出して recipes.json を作り直す。

旧 scrape_wayback.py の問題:
  ページ内の cardno リンクを全部拾い（「戦い方」の文章中のリンクも含む）、
  枚数セルの並びと順番だけで組み合わせていたため、文章中のリンクの分だけずれて
  合計67枚などになっていた。

このスクリプトの方針:
  - <tr> 1行の中に「カード番号」と「枚数セル(1〜4の数字だけ)」が両方ある行だけをカードとして採用
  - 「◆キャラカード◆」などの見出し行から区分を記録
  - 「(パートナー)」表記の行をパートナーとして記録
  - 取得したHTMLは develop/html_cache/ に保存し、2回目以降はネット接続なしで作り直せる

使い方:
  python3 develop/scrape_recipes_html.py fetch      # 未取得のHTMLをWaybackから取得
  python3 develop/scrape_recipes_html.py build      # キャッシュから抽出して out/recipes_html.json を作成
  python3 develop/scrape_recipes_html.py parse FILE # 1ファイルだけ抽出して表示（確認用）
"""

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_recipes import load_card_map, validate  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECIPES_JSON = os.path.join(ROOT, "chaos-sim", "recipes.json")
CACHE_DIR = os.path.join(ROOT, "develop", "html_cache")
OUT_JSON = os.path.join(ROOT, "develop", "out", "recipes_html.json")
DELAY = 1.5

CATEGORY_RE = re.compile(r"◆\s*(キャラ|イベント|セット|エクストラ)\s*カード\s*◆")
CATEGORY_KEY = {"キャラ": "chara", "イベント": "event", "セット": "set", "エクストラ": "extra"}
COUNT_RE = re.compile(r"^\s*([1-9])\s*枚?\s*$")
CARDNO_TEXT_RE = re.compile(r"^\s*([A-Za-z0-9/]{1,8}-[A-Za-z]*\d+[A-Za-z]?)")
DECK_BREAK_RE = re.compile(r"(?:▲\s*デッキレシピ[^<]{0,30}に戻る|デッキレシピTOPに戻る)")


# ---------------------------------------------------------------------------
# 行単位パーサー（入れ子テーブル対応）
# ---------------------------------------------------------------------------

class RowParser(HTMLParser):
    """<tr> ごとに {cells: [text...], links: [cardno...]} を集める。入れ子テーブルはスタックで扱う。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.stack = []  # 開いている tr のリスト（入れ子用）

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.stack.append({"cells": [], "links": [], "cur": None})
        elif tag in ("td", "th") and self.stack:
            self.stack[-1]["cur"] = ""
        elif tag == "a" and self.stack:
            href = dict(attrs).get("href") or ""
            m = re.search(r"cardno=([^&\s\"']+)", href, re.IGNORECASE)
            if m:
                self.stack[-1]["links"].append(urllib.parse.unquote(m.group(1)).upper().strip())
        elif tag == "br" and self.stack and self.stack[-1]["cur"] is not None:
            self.stack[-1]["cur"] += " "

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.stack:
            row = self.stack[-1]
            if row["cur"] is not None:
                row["cells"].append(re.sub(r"\s+", " ", row["cur"]).strip())
                row["cur"] = None
        elif tag == "tr" and self.stack:
            row = self.stack.pop()
            self.rows.append({"cells": row["cells"], "links": row["links"]})

    def handle_data(self, data):
        if self.stack and self.stack[-1]["cur"] is not None:
            self.stack[-1]["cur"] += data


def parse_section(html: str) -> dict | None:
    """1デッキ分のHTML断片からカードリストを抽出する。"""
    p = RowParser()
    p.feed(html)
    p.close()

    cards, partner, category = [], None, None
    for row in p.rows:
        cells, links = row["cells"], row["links"]
        joined = " ".join(cells)
        m = CATEGORY_RE.search(joined)
        if m and len(cells) <= 2:
            category = CATEGORY_KEY[m.group(1)]
            continue
        # カード行: セルが3つ以上で、最後のセルが枚数だけ
        if len(cells) < 3:
            continue
        cm = COUNT_RE.match(cells[-1])
        if not cm:
            continue
        number = None
        if len(links) == 1:
            number = links[0]
        else:
            tm = CARDNO_TEXT_RE.match(cells[0])
            if tm:
                number = tm.group(1).upper()
        if not number:
            continue
        entry = {"number": number, "count": int(cm.group(1))}
        if category:
            entry["category"] = category
        if "パートナー" in cells[0]:
            entry["partner"] = True
            partner = partner or number
        cards.append(entry)

    if len(cards) < 8:
        return None
    return {"cards": cards, "partner": partner, "total": sum(c["count"] for c in cards)}


def parse_page(html: str) -> list[dict]:
    decks = []
    for sec in DECK_BREAK_RE.split(html):
        d = parse_section(sec)
        if d:
            decks.append(d)
    return decks


# ---------------------------------------------------------------------------
# 取得（Wayback）とキャッシュ
# ---------------------------------------------------------------------------

def cache_path(slug: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", slug)
    return os.path.join(CACHE_DIR, f"{safe}.html")


def decode(raw: bytes) -> str:
    m = re.search(rb"charset=[\"']?([A-Za-z0-9_-]+)", raw[:4000])
    encs = ([m.group(1).decode()] if m else []) + ["utf-8", "shift_jis", "euc-jp"]
    for enc in encs:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def fetch(url: str, retries: int = 3) -> str | None:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (recipe-archiver)"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return decode(resp.read())
        except Exception as e:  # noqa: BLE001
            if attempt == retries - 1:
                print(f"  ERROR: {e}")
            time.sleep(2 ** attempt * 2)
    return None


def page_sources(recipes: list[dict]) -> dict[str, str]:
    """source_file(slug) → Wayback URL。既存の source_url から作る。"""
    out = {}
    for r in recipes:
        url = r.get("source_url")
        if url and r["source_file"] not in out:
            out[r["source_file"]] = url
    return out


def cmd_fetch():
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(RECIPES_JSON, encoding="utf-8") as f:
        recipes = json.load(f)
    sources = page_sources(recipes)
    todo = [(s, u) for s, u in sorted(sources.items()) if not os.path.exists(cache_path(s))]
    print(f"ページ数: {len(sources)} / 未取得: {len(todo)}")
    for i, (slug, url) in enumerate(todo, 1):
        # id_ 付きURLにするとWaybackのツールバー無しの元HTMLが返る
        raw_url = re.sub(r"/web/(\d+)/", r"/web/\1id_/", url)
        print(f"[{i}/{len(todo)}] {slug}", flush=True)
        html = fetch(raw_url)
        if html:
            with open(cache_path(slug), "w", encoding="utf-8") as f:
                f.write(html)
        time.sleep(DELAY)


def cmd_build():
    with open(RECIPES_JSON, encoding="utf-8") as f:
        recipes = json.load(f)
    card_map = load_card_map()

    by_slug: dict[str, list[dict]] = {}
    for r in recipes:
        if r.get("source_url"):
            by_slug.setdefault(r["source_file"], []).append(r)

    out, stats = [], {"pages": 0, "cached": 0, "decks": 0, "ok": 0, "count_mismatch": 0}
    for slug, olds in sorted(by_slug.items()):
        stats["pages"] += 1
        path = cache_path(slug)
        if not os.path.exists(path):
            out.extend(olds)  # 未取得のページは旧データのまま残す
            continue
        stats["cached"] += 1
        with open(path, encoding="utf-8") as f:
            decks = parse_page(f.read())
        if len(decks) != len(olds):
            stats["count_mismatch"] += 1
        for i, d in enumerate(decks):
            base = dict(olds[i]) if i < len(olds) else dict(olds[0], rank=i + 1, id=f"{slug}_{i + 1}")
            base.pop("flags", None)
            base.update(cards=d["cards"], total=d["total"], partner=d["partner"] or "", method="html_v2")
            base["issues"] = validate(base, card_map)
            base["validated"] = not base["issues"]
            stats["decks"] += 1
            stats["ok"] += base["validated"]
            out.append(base)

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(stats, ensure_ascii=False))
    print(f"保存: {OUT_JSON}")


def cmd_parse(path: str):
    with open(path, "rb") as f:
        html = decode(f.read())
    for i, d in enumerate(parse_page(html), 1):
        print(f"--- deck {i}: total={d['total']} partner={d['partner']}")
        for c in d["cards"]:
            print(f"  {c.get('category', '?'):6} {c['number']:14} {c['count']}{'  (P)' if c.get('partner') else ''}")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("fetch", "build", "parse"):
        print(__doc__)
        sys.exit(1)
    if sys.argv[1] == "fetch":
        cmd_fetch()
    elif sys.argv[1] == "build":
        cmd_build()
    else:
        cmd_parse(sys.argv[2])
