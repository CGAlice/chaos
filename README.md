# ChaosTCG アーカイブ & シミュレータ

サービスを終了したトレーディングカードゲーム「ChaosTCG」のルール・カード・デッキレシピを保存し、
ブラウザで遊べる一人回しシミュレータとデッキ作成ツールを公開するリポジトリです。

公開URL: https://chaos.freedom-dreamer.workers.dev/

## 構成

```
chaos-sim/            公開するWebアプリ（Cloudflare Workers の静的アセット）
  index.html          一人回しシミュレータ
  deck.html           デッキ作成
  recipe.html         デッキレシピデータベース
  neo_standard.html   ネオスタンダード規定（公式ページの保存版）
  css/                base.css（共通）とページごとのスタイル
  js/                 common.js（共通処理）とページごとのスクリプト
  images/             カード画像の保存版（遊々亭が読めないときの予備、約16,000枚）
  data/
    card_map.json     カード番号 → 名前・画像・種別・作品ID（image_local は予備のカード画像）
    os_map.json       OS（作品グループ）と混合ルール
    recipes.json      大会デッキレシピ（2830件）
data/
  chaos_cards.db      カード情報の SQLite（tools/cards で取得）
  chaos_qa.csv        公式Q&A
docs/
  rules/              総合ルール・フロアルールなどの Markdown と元PDF（pdf/）
  dev/                開発時の調査・設計メモ
tools/                データ作成用の Python スクリプト（アプリの動作には不要）
  common.py           パスの定義
  cards/              カード情報の取得（遊々亭）、予備のカード画像の登録
  recipes/            デッキレシピの抽出・OCR・検証・統合
    corrections/      画像を目視で確認した手修正（manual.json）と記録用スクリプト
shots/                公式サイトのスクリーンショット（recipe/ はレシピ画像の元データ）
wrangler.toml         デプロイ設定（assets = chaos-sim）
```

`recipes.json` の `source_img` は GitHub 上の `shots/recipe/` を直接参照しているため、
`shots/` は移動しないでください。

## アプリをローカルで動かす

ビルドは不要です。`chaos-sim/` を静的サーバーで配信します（`file://` では JSON を読み込めません）。

```bash
cd chaos-sim && python3 -m http.server 8000
```

http://localhost:8000/ を開きます。デッキと手修正はブラウザの localStorage に保存されます。

## デプロイ

```bash
npx wrangler deploy
```

## カード画像

カード画像は遊々亭の画像を表示しています（`card_map.json` の `image`）。
遊々亭の画像が読み込めなかったときの保険として、リポジトリ内の `chaos-sim/images/` に
画像を保存しており、自動でこちらに切り替わります（`image_local`）。15,770枚中 15,768枚に予備があります
（TP-032・TP-067 は遊々亭のSR/SC版画像が消えていたため、同じ番号の通常版（R/C）画像で代用。
PR-100・妖々-074SR は画像が見つからず予備なし）。
切り替えは `js/common.js` の `registerImageFallbacks` が行います。

予備の無いカードの画像を遊々亭から取得し、`image_local` を更新するには次を実行します（どちらも何度実行しても安全です）。

```bash
python3 tools/cards/fetch_missing_images.py
python3 tools/cards/link_local_images.py
```

## デッキレシピのデータ

`chaos-sim/data/recipes.json` が正です。1件の形は次のとおりです。

```json
{"id": "wgp2017_hakata_4", "year": 2017, "event_type": "WGP", "location": "博多", "rank": 4,
 "partner": "RE-001", "cards": [{"number": "RE-001", "count": 4}, ...], "total": 60,
 "source_file": "-recipe-wgp2017_hakata.png", "source_img": "https://raw.githubusercontent.com/..."}
```

### 検証

```bash
python3 tools/recipes/validate_recipes.py
```

60枚・パートナーあり・番号が `card_map.json` にある・1〜4枚・重複行なし、を確認します。
元のページ自体が60枚でないレシピ（56〜59枚、枚数制限のないカードなど）もそのまま収録しているため、
すべてがOKになるわけではありません。

HTML から取り込んだレシピは、行がずれても合計60枚のままになることがあり、上の検証では見つかりません。
スクリーンショットの OCR 結果と突き合わせて、食い違うものを一覧にできます（食い違いの大半は OCR 側の読み違いなので、画像を見て判断します）。

```bash
python3 tools/recipes/ocr_recipes.py run       # 全画像を OCR（数十分かかります）
python3 tools/recipes/crosscheck_html.py       # tools/out/crosscheck_html.json に食い違いを出力
```

### 1件だけ直す

画像を見て正しい内容を `manual.json` に記録します。

```bash
python3 tools/recipes/corrections/add.py wgp2017_hakata_4 "RE-001x4 RE-002x4 ..." --note "理由"
python3 tools/recipes/corrections/add.py list_newcomer_1 --drop --note "デッキではないページ"
```

記録した修正は、次の統合で `recipes.json` に反映されます。

### 全体を作り直す（統合パイプライン）

中間生成物は `tools/out/` と `tools/cache/` に出力されます（git 管理外）。

```bash
python3 tools/recipes/ocr_recipes.py run          # shots/recipe の画像を OCR（Tesseract が必要）
python3 tools/recipes/fix_html_shift.py           # HTML由来レシピの行ずれを修正
python3 tools/recipes/merge_recipes.py            # 統合してレポートを tools/out/merge_report.md に出力
python3 tools/recipes/merge_recipes.py --apply    # recipes.json を上書き
```

優先順位は 手修正 > HTML > OCR です。

## 依存

- アプリ: なし（素の HTML / CSS / JavaScript）
- tools: Python 3、Pillow、numpy、Tesseract（OCR）、requests・BeautifulSoup（取得系）
