"""デッキレシピ画像 (shots/recipe/*.png) からカード番号と枚数を読み取る（Tesseract 版 v2）。

旧 ocr_recipes.py との違い:
  - 文字だけを残す前処理（暗い画素だけ残す二値化 + 表の罫線の除去）で、色付き背景や罫線に引きずられない
  - 行ごとに「左端のカード番号」と「右端の枚数列にある1〜4の数字」を位置で組み合わせる
  - card_map.json による番号補正（O/0, I/1 などの誤認）と、合計60枚などの検証を必ず通す

使い方:
  python3 develop/ocr_recipes_v2.py page FILE.png        # 1画像を読んで結果を表示
  python3 develop/ocr_recipes_v2.py run [--only STEM...]  # 全画像を読んで develop/out/recipes_ocr_v2.json に保存
"""

import json
import os
import re
import subprocess
import sys
import tempfile

os.environ.setdefault("OMP_THREAD_LIMIT", "1")  # 並列実行時のスレッド取り合いを防ぐ
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_recipes import load_card_map, validate  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECIPE_DIR = os.path.join(ROOT, "shots", "recipe")
OUT_JSON = os.path.join(ROOT, "develop", "out", "recipes_ocr_v2.json")

SCALE = 2
STRIP_SCALE = int(os.environ.get("OCR_STRIP_SCALE", "3"))
DARK = 120            # これより暗い画素を文字とみなす
HLINE = 120           # この長さ以上の横の連続は罫線として消す（元画像px）
VLINE = 40            # この長さ以上の縦の連続は罫線として消す（元画像px）
CHUNK = 1600          # Tesseract に渡す縦の分割幅（元画像px）
OVERLAP = 60

CARD_MAP = load_card_map()
CARD_SET = set(CARD_MAP)


# ---------------------------------------------------------------------------
# 前処理
# ---------------------------------------------------------------------------

def _runs(mask: np.ndarray, axis: int, length: int) -> np.ndarray:
    """mask の中で axis 方向に length 以上続く部分を True にして返す。"""
    m = mask if axis == 1 else mask.T
    out = np.zeros_like(m)
    for i, row in enumerate(m):
        if not row.any():
            continue
        d = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
        starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
        for s, e in zip(starts, ends):
            if e - s >= length:
                out[i, s:e] = True
    return out if axis == 1 else out.T


def _background(g: np.ndarray, block: int = 48) -> np.ndarray:
    """ブロックごとの明るさの最頻的な値（75パーセンタイル）を背景とみなす。濃い色の背景のページ対策。"""
    h, w = g.shape
    H, W = -(-h // block) * block, -(-w // block) * block
    pad = np.pad(g, ((0, H - h), (0, W - w)), mode="edge").astype(np.int16)
    blocks = pad.reshape(H // block, block, W // block, block).transpose(0, 2, 1, 3).reshape(H // block, W // block, -1)
    bg = np.percentile(blocks, 75, axis=2).astype(np.int16)
    return np.repeat(np.repeat(bg, block, 0), block, 1)[:h, :w]


def preprocess(path: str) -> np.ndarray:
    g = np.array(Image.open(path).convert("L"))
    ink = g < np.minimum(DARK, _background(g) - 30)
    lines = _runs(ink, 1, HLINE) | _runs(ink, 0, VLINE)
    return ink & ~lines


# ---------------------------------------------------------------------------
# OCR
# ---------------------------------------------------------------------------

def tesseract_words(ink: np.ndarray, y_off: int) -> list[dict]:
    img = Image.fromarray(np.where(ink, 0, 255).astype("uint8"))
    img = img.resize((img.width * SCALE, img.height * SCALE), Image.LANCZOS)
    with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
        img.save(tmp.name)
        tsv = subprocess.run(
            ["tesseract", tmp.name, "-", "--psm", "4", "-l", "eng", "tsv"],
            capture_output=True, text=True, check=False, timeout=180,
        ).stdout
    words = []
    for line in tsv.splitlines()[1:]:
        p = line.split("\t")
        if len(p) < 12 or not p[11].strip():
            continue
        words.append({
            "text": p[11].strip(),
            "x": int(p[6]) // SCALE, "y": int(p[7]) // SCALE + y_off,
            "w": int(p[8]) // SCALE, "h": int(p[9]) // SCALE,
        })
    return words


def page_words(ink: np.ndarray) -> list[dict]:
    h = ink.shape[0]
    words, y = [], 0
    while y < h:
        y1 = min(h, y + CHUNK)
        for w in tesseract_words(ink[y:y1], y):
            # 重なり部分は上側チャンクを優先
            if y > 0 and w["y"] < y + OVERLAP // 2:
                continue
            if y1 < h and w["y"] >= y1 - OVERLAP // 2:
                continue
            words.append(w)
        y = y1 - OVERLAP if y1 < h else h
    return words


# ---------------------------------------------------------------------------
# カード番号の正規化
# ---------------------------------------------------------------------------

_CONFUSE = {"O": "0", "0": "O", "I": "1", "1": "I", "L": "1", "Z": "2", "2": "Z",
            "S": "5", "5": "S", "B": "8", "8": "B", "D": "0", "Q": "0", "G": "6", "6": "G", "F": "7", "T": "7"}
_PREFIXES = {k.split("-")[0] for k in CARD_MAP if "-" in k}
_BY_SHAPE: dict[str, list[str]] = {}
for _k in CARD_MAP:
    _BY_SHAPE.setdefault(re.sub(r"[^0-9]", "", _k.split("-", 1)[-1]), []).append(_k)


def _variants(s: str, depth: int = 3):
    out = {s}
    frontier = {s}
    for _ in range(depth):
        nxt = set()
        for v in frontier:
            for i, ch in enumerate(v):
                if ch in _CONFUSE:
                    nxt.add(v[:i] + _CONFUSE[ch] + v[i + 1:])
        nxt -= out
        out |= nxt
        frontier = nxt
    return out


_KANJI_PREFIX = [("々", "妖々"), ("妖", "妖々"), ("永", "永夜"), ("夜", "永夜"),
                 ("紅", "紅魔"), ("魔", "紅魔"), ("花", "花風"), ("風", "花風")]


def _edit1(a: str, b: str) -> bool:
    if abs(len(a) - len(b)) > 1 or a == b:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    s, l = (a, b) if len(a) < len(b) else (b, a)
    return any(l[:i] + l[i + 1:] == s for i in range(len(l)))


def _fix_prefix(pre: str) -> list[str]:
    for ch, k in _KANJI_PREFIX:
        if ch in pre:
            return [k]
    cands = [pre] if pre in _PREFIXES else []
    cands += [v for v in _variants(pre) if v in _PREFIXES and v != pre]
    # S/F の / が F・I・A などに化けるケース (SFF, SIF, SI, SF, SA)
    if pre[0] == "S" and len(pre) <= 3 and "S/F" not in cands:
        cands.append("S/F")
    # 1文字の抜け・余分・置換 (TPS → TPSP など)
    cands += sorted(p for p in _PREFIXES if _edit1(pre, p) and p not in cands and len(p) >= 2)
    return cands or [pre]


def normalize_cardno(raw: str) -> str | None:
    """OCR 結果をカード番号に正規化する。番号らしくなければ None。"""
    s = raw.upper().strip("()[]|.,:;'\"!")
    s = re.sub(r"\(.*$", "", s)
    if s in CARD_SET:
        return s
    if "-" not in s:
        return None
    pre, rest = s.split("-", 1)
    if not (1 <= len(pre) <= 6) or not (1 <= len(rest) <= 8):
        return None
    if not re.match(r"^[A-Z0-9/]+$", rest) or not re.match(r"^[A-Z0-9/々\u4e00-\u9fff]+$", pre):
        return None
    # 見出し行の化け (O7A-FO など) を除外: 番号部分に数字らしい文字が2つ以上必要
    if sum(ch in "0123456789OIDQ" for ch in rest) < 2:
        return None
    rests = [rest] + [rest[:i] + rest[i + 1:] for i in range(len(rest)) if len(rest) > 3]
    for p in _fix_prefix(pre):
        for rr in rests:
            for r in sorted(_variants(rr), key=lambda v: sum(a != b for a, b in zip(v, rr))):
                if f"{p}-{r}" in CARD_SET:
                    return f"{p}-{r}"
    # 末尾のゴミ1文字 (BPR001L など)
    if pre not in _PREFIXES and len(pre) < 2:
        return None  # 「5-08」のようなゴミ
    if len(rest) > 2 and rest[-1].isalpha():
        return normalize_cardno(f"{pre}-{rest[:-1]}") or f"{pre}-{rest}"
    return f"{pre}-{rest}"


# ---------------------------------------------------------------------------
# 行の組み立てとデッキ分割
# ---------------------------------------------------------------------------

def group_lines(words: list[dict]) -> list[list[dict]]:
    words = sorted(words, key=lambda w: (w["y"] + w["h"] / 2, w["x"]))
    lines, cur, cy = [], [], None
    for w in words:
        c = w["y"] + w["h"] / 2
        if cur and abs(c - cy) > 7:
            lines.append(sorted(cur, key=lambda v: v["x"]))
            cur = []
        cur.append(w)
        cy = c if len(cur) == 1 else (cy * (len(cur) - 1) + c) / len(cur)
    if cur:
        lines.append(sorted(cur, key=lambda v: v["x"]))
    return lines


def extract_rows(words: list[dict]) -> list[dict]:
    rows = []
    for line in group_lines(words):
        num = None
        for w in line[:2]:  # 番号は行の先頭付近
            num = normalize_cardno(w["text"])
            if num:
                num_x = w["x"]
                break
        if not num:
            continue
        last = line[-1]
        t = last["text"].translate(str.maketrans("lI|", "111")).strip(".,")
        cnt = int(t) if t.isdigit() and len(t) == 1 else None
        rows.append({
            "number": num, "count": cnt, "y": line[0]["y"], "x": num_x,
            "count_x": last["x"], "partner_mark": any("(" in w["text"] for w in line[:3]),
        })
    return rows


def split_decks(rows: list[dict]) -> list[list[dict]]:
    if not rows:
        return []
    gaps = [b["y"] - a["y"] for a, b in zip(rows, rows[1:])]
    pitch = float(np.median([g for g in gaps if g > 0] or [25]))
    decks, cur = [], [rows[0]]
    for prev, r in zip(rows, rows[1:]):
        # 見出し行1〜2本分の隙間は同じデッキ、それ以上離れたら別デッキ
        if r["y"] - prev["y"] > pitch * 4.5 or abs(r["x"] - prev["x"]) > 80:
            decks.append(cur)
            cur = []
        cur.append(r)
    decks.append(cur)
    return [d for d in decks if len(d) >= 8]


def fix_counts(deck: list[dict]) -> None:
    """枚数列の位置から外れた数字（カード名の一部など）は枚数として扱わない。"""
    xs = [r["count_x"] for r in deck if r["count"]]
    if not xs:
        return
    col = float(np.median(xs))
    for r in deck:
        if r["count"] and abs(r["count_x"] - col) > 40:
            r["count"] = None


def _strip_words(ink: np.ndarray, y0: int, y1: int, x0: int, x1: int, whitelist: str,
                 lang: str = "eng", psm: str = "6") -> list[dict]:
    """ink の矩形を切り出して Tesseract で読み、ページ座標の単語リストを返す。"""
    crop = ink[y0:y1, max(0, x0):x1]
    if crop.dtype == bool:
        img = Image.fromarray(np.where(crop, 0, 255).astype("uint8"))
    else:  # 濃淡画像: 背景を白・文字を黒に引き伸ばす
        c = crop.astype(float)
        lo, hi = np.percentile(c, 2), np.percentile(c, 80)
        img = Image.fromarray((np.clip((c - lo) / max(1.0, hi - lo), 0, 1) * 255).astype("uint8"))
    k = STRIP_SCALE
    img = img.resize((img.width * k, img.height * k), Image.BICUBIC)
    with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
        img.save(tmp.name)
        tsv = subprocess.run(
            ["tesseract", tmp.name, "-", "--psm", psm, "-l", lang]
            + (["-c", f"tessedit_char_whitelist={whitelist}"] if whitelist else []) + ["tsv"],
            capture_output=True, text=True, check=False, timeout=180,
        ).stdout
    out = []
    for line in tsv.splitlines()[1:]:
        p = line.split("\t")
        if len(p) < 12 or not p[11].strip():
            continue
        out.append({"text": p[11].strip(), "x": int(p[6]) // k + max(0, x0),
                    "y": int(p[7]) // k + y0, "h": int(p[9]) // k})
    return out


CARDNO_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-/()"


def reread_deck(ink: np.ndarray, deck: list[dict], count_col: float | None,
                gray: np.ndarray | None = None) -> list[dict]:
    """番号列と枚数列だけを切り出して読み直す（色付き背景・カード名に邪魔されない）。"""
    y0 = max(0, min(r["y"] for r in deck) - 40)
    y1 = min(ink.shape[0], max(r["y"] for r in deck) + 40)
    nx0 = int(np.median([r["x"] for r in deck])) - 8
    # 番号列の右端: 番号の文字幅のおおよその最大値
    nx1 = nx0 + 190
    nums = []
    src = gray if (gray is not None and os.environ.get("OCR_NUM_SRC", "gray") == "gray") else ink
    for w in _strip_words(src, y0, y1, nx0, nx1, CARDNO_CHARS):
        n = normalize_cardno(w["text"])
        if n:
            nums.append({"number": n, "yc": w["y"] + w["h"] / 2, "paren": "(" in w["text"],
                         "raw_pre": w["text"].upper().split("-")[0]})
    # 同じ行が複数単語に分かれた場合は先頭だけ
    dedup = []
    for n in nums:
        if dedup and abs(n["yc"] - dedup[-1]["yc"]) < 8:
            continue
        dedup.append(n)
    counts = []
    if count_col is not None:
        counts = []
        for src in ([ink] + ([gray] if gray is not None else [])):
            cw = _strip_words(src, y0, y1, int(count_col) - 25, int(count_col) + 40, "0123456789")
            got = [(w["y"] + w["h"] / 2, int(w["text"])) for w in cw if w["text"].isdigit() and len(w["text"]) == 1]
            if len(got) > len(counts):
                counts = got
            if len(counts) >= len(dedup):
                break
    rows = []
    for n in dedup:
        near = [c for yc, c in counts if abs(yc - n["yc"]) < 9]
        rows.append({"number": n["number"], "count": near[0] if near else 0, "paren": n["paren"], "yc": n["yc"],
                     "exact": n["raw_pre"] == n["number"].split("-")[0]})
    # card_map に無い番号は、その行だけ日本語OCRで読み直す (妖々-042 などの漢字接頭辞, TPsp の小文字)
    for r in rows:
        if r["number"] in CARD_SET and r.get("exact"):
            continue
        yc = int(r["yc"])
        for lang in ("jpn", "jpn+eng"):
            ws = _strip_words(ink, max(0, yc - 13), yc + 13, nx0, nx1, "", lang=lang, psm="7")
            text = "".join(w["text"] for w in ws).replace("ー", "-").replace("—", "-").replace("–", "-")
            m = re.search(r"([^\s(（]{1,6}-[A-Za-z0-9]{2,8})", text)
            n = normalize_cardno(m.group(1)) if m else None
            if n and n in CARD_SET:
                r["number"] = n
                break
    # 2段目で読めなかった行は1段目の結果で補う
    for r in deck:
        if not any(abs(x["yc"] - (r["y"] + 8)) < 14 for x in rows):
            rows.append({"number": r["number"], "count": r["count"] or 0, "paren": r["partner_mark"], "yc": r["y"] + 8})
    rows.sort(key=lambda x: x["yc"])
    return rows


def _fix_by_deck_context(rows: list[dict]) -> None:
    """card_map に無い番号を、同じデッキで使われている接頭辞で補正する (/-205 → S/F-205 など)。"""
    prefixes = {r["number"].split("-")[0] for r in rows if r["number"] in CARD_SET}
    for r in rows:
        if r["number"] in CARD_SET or "-" not in r["number"]:
            continue
        pre, rest = r["number"].split("-", 1)
        for p in sorted(prefixes):
            if (not pre.strip("/") or p.endswith(pre) or p.startswith(pre)) and f"{p}-{rest}" in CARD_SET:
                r["number"] = f"{p}-{rest}"
                break


def _deck_record(rows: list[dict]) -> dict:
    _fix_by_deck_context(rows)
    cards = [{"number": r["number"], "count": r["count"] or 0} for r in rows]
    partner = next((r["number"] for r in rows if CARD_MAP.get(r["number"], {}).get("type") == "partner"), None)
    if not partner:
        partner = next((r["number"] for r in rows if r.get("paren")), None) or (rows[0]["number"] if rows else None)
    return {"cards": cards, "partner": partner, "total": sum(c["count"] for c in cards)}


def _guess_count_col(ink: np.ndarray, deck: list[dict]) -> float | None:
    """枚数がOCRで拾えなかったとき、カード行の右端にある文字の塊の位置を枚数列とみなす。"""
    x0 = int(np.median([r["x"] for r in deck])) + 250
    band = np.zeros(ink.shape[1], dtype=int)
    for r in deck:
        band += ink[r["y"]:r["y"] + 16].sum(0)
    xs = np.where(band[x0:] > len(deck))[0]
    if not len(xs):
        return None
    right = xs[-1]
    left = right
    while left - 1 in xs:
        left -= 1
    return float(x0 + left)


def read_image(path: str) -> list[dict]:
    ink = preprocess(path)
    gray = np.array(Image.open(path).convert("L"))
    rows = extract_rows(page_words(ink))
    # 枚数列の位置: 1桁の数字が最も多く集まる x
    xs = [r["count_x"] for r in rows if r["count"] and 1 <= r["count"] <= 4]
    count_col = float(np.median(xs)) if xs else None
    out = []
    for deck in split_decks(rows):
        fix_counts(deck)
        first = _deck_record([dict(r, paren=r["partner_mark"]) for r in deck])
        if not validate(first, CARD_MAP) and os.environ.get("OCR_ALWAYS_PASS2", "1") != "1":
            first["pass"] = 1
            out.append(first)
            continue
        dxs = [r["count_x"] for r in deck if r["count"]]
        col = float(np.median(dxs)) if len(dxs) >= 5 else count_col
        if col is None:
            col = _guess_count_col(ink, deck)
        second = _deck_record(reread_deck(ink, deck, col, gray))
        second["pass"] = 2
        # 検証NGの数が少ない方を採用
        best = second if len(validate(second, CARD_MAP)) <= len(validate(first, CARD_MAP)) else first
        # 目視確認用の切り出し位置（元画像の座標）
        best["region"] = {
            "y0": max(0, min(r["y"] for r in deck) - 45),
            "y1": min(ink.shape[0], max(r["y"] for r in deck) + 40),
            "nx0": int(np.median([r["x"] for r in deck])) - 10,
            "count_col": int(col) if col is not None else None,
        }
        out.append(best)
    return out


# ---------------------------------------------------------------------------
# 実行
# ---------------------------------------------------------------------------

def _work(fname: str):
    try:
        return fname, read_image(os.path.join(RECIPE_DIR, fname)), None
    except Exception as e:  # noqa: BLE001
        return fname, [], repr(e)


def cmd_page(path: str):
    for i, d in enumerate(read_image(path), 1):
        r = {"partner": d["partner"], "cards": d["cards"]}
        print(f"--- deck {i}: total={d['total']} partner={d['partner']} issues={validate(r, CARD_MAP)}")
        print("  " + " ".join(f"{c['number']}x{c['count']}" for c in d["cards"]))


def cmd_run(only: list[str]):
    files = sorted(f for f in os.listdir(RECIPE_DIR) if f.endswith(".png"))
    if only:
        files = [f for f in files if any(o in f for o in only)]
    results = {}
    with ProcessPoolExecutor() as ex:
        for i, (fname, decks, err) in enumerate(ex.map(_work, files), 1):
            results[fname] = {"decks": decks, "error": err}
            ok = sum(not validate(d, CARD_MAP) for d in decks)
            print(f"[{i}/{len(files)}] {fname}: decks={len(decks)} ok={ok}{' ERR ' + err if err else ''}", flush=True)
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print(f"保存: {OUT_JSON}")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "page":
        cmd_page(sys.argv[2])
    elif len(sys.argv) >= 2 and sys.argv[1] == "run":
        only = sys.argv[3:] if len(sys.argv) > 2 and sys.argv[2] == "--only" else []
        cmd_run(only)
    else:
        print(__doc__)
        sys.exit(1)
