"""予備画像 (image_local) が無いカードの画像を遊々亭から取得し、chaos-sim/images/ に保存する。

- 200x280 版を取得する（無ければ card_map の 100x140 版）
- ファイル名はカード番号から作る（小文字、"/" を除く、空白は "_"）。
  link_local_images.py の照合でそのまま対応付けられる名前にしている
- 既にあるファイルは取得しない（途中で止めても再実行で続きから）
- 遊々亭への負担を避けるため、1件ごとに間隔を空ける

使い方:
  python3 tools/cards/fetch_missing_images.py
  python3 tools/cards/link_local_images.py   # image_local を登録
"""
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common  # noqa: E402

IMAGES_DIR = common.APP_DIR / "images"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; ChaosTCG-archiver/1.0)"}
INTERVAL = 1.5  # 秒


def file_name(number):
    return number.lower().replace("/", "").replace(" ", "_") + ".jpg"


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    Image.open(io.BytesIO(data)).verify()  # 画像として読めるか
    return data


def main():
    card_map = json.load(open(common.CARD_MAP, encoding="utf-8"))
    targets = [(n, i["image"]) for n, i in card_map.items() if not i.get("image_local") and i.get("image")]
    print(f"対象: {len(targets)}件", flush=True)
    ok = skipped = 0
    failed = []
    for k, (number, url) in enumerate(targets, 1):
        path = IMAGES_DIR / file_name(number)
        if path.exists():
            skipped += 1
            continue
        data = None
        for u in (url.replace("/100_140/", "/200_280/"), url):
            try:
                data = fetch(u)
                break
            except (urllib.error.URLError, OSError, ValueError) as e:
                err = f"{u}: {e}"
            finally:
                time.sleep(INTERVAL)
        if data is None:
            failed.append((number, err))
            continue
        path.write_bytes(data)
        ok += 1
        if k % 100 == 0:
            print(f"  {k}/{len(targets)} 取得 {ok} / 失敗 {len(failed)}", flush=True)
    print(f"完了: 取得 {ok} / 既存 {skipped} / 失敗 {len(failed)}")
    for number, err in failed:
        print(f"  失敗 {number}: {err}")


if __name__ == "__main__":
    main()
