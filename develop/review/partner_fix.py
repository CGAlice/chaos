"""OCR 合計が足りないデッキで、先頭のパートナー行（2行折返しで OCR が落とす）を読み直して候補を作る。"""
import json, os, re, subprocess, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from ocr_recipes_v2 import RECIPE_DIR, normalize_cardno
CM = set(json.load(open(os.path.join(HERE, "../../chaos-sim/card_map.json"))))

def tess(im, wl, psm=6):
    p = "/tmp/claude-0/s/898246544464/scratchpad/pf.png"; im.save(p)
    out = subprocess.run(["tesseract", p, "-", "--psm", str(psm), "-c", f"tessedit_char_whitelist={wl}"],
                         capture_output=True, text=True, env=dict(os.environ, OMP_THREAD_LIMIT="1")).stdout
    return out

def read_partner(x):
    r = x["region"]; im = Image.open(os.path.join(RECIPE_DIR, x["page"])).convert("L")
    for a, b in ((-2, 26), (2, 30), (-6, 22), (6, 34)):
        band = im.crop((max(0, r["nx0"] - 8), r["y0"] + a, r["nx0"] + 260, r["y0"] + b))
        band = band.resize((band.width * 3, band.height * 3), Image.LANCZOS)
        p = "/tmp/claude-0/s/898246544464/scratchpad/pf.png"; band.save(p)
        txt = subprocess.run(["tesseract", p, "-", "--psm", "7", "-l", "eng"], capture_output=True, text=True,
                             env=dict(os.environ, OMP_THREAD_LIMIT="1")).stdout
        for tok in re.findall(r"[A-Za-z]{1,6}-[A-Za-z0-9]{2,8}", txt)[:1]:
            n = normalize_cardno(tok)
            if n and n in CM:
                return n
    return None

if __name__ == "__main__":
    q = [x for x in json.load(open(os.path.join(HERE, "queue_todo.json"))) if x["crop"]]
    m = json.load(open(os.path.join(HERE, "manual.json")))
    res = {}
    for x in q:
        if x["id"] in m: continue
        tot = sum(c["count"] for c in x["ocr"])
        if not 56 <= tot <= 59: continue
        nums = [c["number"] for c in x["ocr"]]
        if not all(n in CM for n in nums) or any(c["count"] < 1 or c["count"] > 4 for c in x["ocr"]): continue
        p = read_partner(x)
        ok = p is not None and p not in nums
        res[x["id"]] = {"partner": p, "ok": ok, "count": 60 - tot}
        print(x["id"], p, ok, flush=True)
    json.dump(res, open("/tmp/claude-0/s/898246544464/scratchpad/partner_fix.json", "w"), ensure_ascii=False, indent=1)
