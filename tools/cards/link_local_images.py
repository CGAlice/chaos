"""card_map.json に、リポジトリ内のカード画像 (chaos-sim/images/) を予備として登録する。

- 表示には遊々亭の画像 (image) を使い、読み込めなかったときだけ image_local に切り替える
- カード番号とファイル名が一致する画像がある場合: image_local を "images/<ファイル名>" にする
- 無い場合: image_local は付けない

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

    local = 0
    for number, info in card_map.items():
        info.pop("image_local", None)
        files = by_name.get(norm(number), [])
        f = PREFERRED.get(number) or (files[0] if len(files) == 1 else None)
        if f:
            info["image_local"] = f"images/{f}"
            local += 1
        elif len(files) > 1:
            print(f"  候補が複数あるため予備なし: {number} {files}")

    with open(common.CARD_MAP, "w", encoding="utf-8") as fh:
        json.dump(card_map, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"予備画像あり: {local}件 / 全{len(card_map)}件")


if __name__ == "__main__":
    main()
