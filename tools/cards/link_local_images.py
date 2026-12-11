"""card_map.json の画像を、リポジトリ内のカード画像 (chaos-sim/images/) に向ける。

- カード番号とファイル名が一致する画像がある場合: image を "images/<ファイル名>" にする
- 無い場合: これまで通り遊々亭の画像 URL を使う
- 遊々亭の URL は image_yuyutei に残す（出典・予備）

番号とファイル名は、大文字小文字と区切り文字（- _ / 空白）を無視して照合する。
何度実行しても同じ結果になる。

使い方: python3 tools/cards/link_local_images.py
"""
import json
import os
import re
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common  # noqa: E402

IMAGES_DIR = common.APP_DIR / "images"

# 同じ番号に複数のファイルがある場合に、目視で確認して決めたもの
PREFERRED = {
    "AG-PR017": "ag_pr017.jpg",  # ag-pr017.jpg は別カード
}


def norm(s):
    return re.sub(r"[-_ /]", "", s.lower())


def main():
    card_map = json.load(open(common.CARD_MAP, encoding="utf-8"))
    by_name = defaultdict(list)
    for f in sorted(os.listdir(IMAGES_DIR)):
        if f.lower().endswith((".jpg", ".jpeg", ".png")):
            by_name[norm(os.path.splitext(f)[0])].append(f)

    local = remote = 0
    for number, info in card_map.items():
        yuyutei = info.get("image_yuyutei") or info.get("image", "")
        if yuyutei.startswith("http"):
            info["image_yuyutei"] = yuyutei
        files = by_name.get(norm(number), [])
        f = PREFERRED.get(number) or (files[0] if len(files) == 1 else None)
        if f:
            info["image"] = f"images/{f}"
            local += 1
        else:
            if len(files) > 1:
                print(f"  候補が複数あるため遊々亭を使用: {number} {files}")
            info["image"] = yuyutei
            remote += 1

    with open(common.CARD_MAP, "w", encoding="utf-8") as fh:
        json.dump(card_map, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"ローカル画像: {local}件 / 遊々亭: {remote}件")


if __name__ == "__main__":
    main()
