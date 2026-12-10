"""tools/ 配下のスクリプトで共通に使うパス。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

APP_DIR = ROOT / "chaos-sim"            # 公開するアプリ（wrangler の assets）
APP_DATA = APP_DIR / "data"
CARD_MAP = APP_DATA / "card_map.json"
OS_MAP = APP_DATA / "os_map.json"
RECIPES = APP_DATA / "recipes.json"

DATA_DIR = ROOT / "data"
CARDS_DB = DATA_DIR / "chaos_cards.db"

SHOTS_DIR = ROOT / "shots"
RECIPE_SHOTS = SHOTS_DIR / "recipe"

OUT_DIR = ROOT / "tools" / "out"        # 中間生成物（git 管理外）
CACHE_DIR = ROOT / "tools" / "cache"    # 取得した HTML など（git 管理外）

MANUAL = ROOT / "tools" / "recipes" / "corrections" / "manual.json"
