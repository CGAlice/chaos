'use strict';
// 全ページ共通の処理（データ読み込み・デッキ保存・カード種別判定）

const DATA_DIR = 'data/';
const DECKS_KEY = 'chaos_decks';

/** data/ 配下の JSON を読み込む */
function loadJSON(name) {
  return fetch(DATA_DIR + name).then(r => {
    if (!r.ok) throw new Error(`${name} の読み込みに失敗しました (${r.status})`);
    return r.json();
  });
}

/** 保存済みデッキ一覧 [{name, partner, cards:[{number, count}]}] */
function loadDecks() { return JSON.parse(localStorage.getItem(DECKS_KEY) || '[]'); }
function saveDecks(decks) { localStorage.setItem(DECKS_KEY, JSON.stringify(decks)); }

/** エクストラデッキに入るカードか（card_map に種別が無い番号は番号の形で判定） */
function isExtraCard(cardMap, number) {
  const info = cardMap[number];
  if (info && info.type === 'extra') return true;
  const n = (number || '').toUpperCase();
  return n.includes('EX') || n.endsWith('SP');
}

/* カード画像の予備
   表示は遊々亭の画像 (image) を使い、読み込めなかったときだけ
   リポジトリ内の画像 (image_local) に切り替える。 */
const _imageFallbacks = new Map();
const _imageKey = url => url.replace('/200_280/', '/100_140/');

/** card_map を読み込んだあとに呼ぶ */
function registerImageFallbacks(cardMap) {
  for (const info of Object.values(cardMap)) {
    if (info.image && info.image_local) _imageFallbacks.set(_imageKey(info.image), info.image_local);
  }
}

// img の error はバブリングしないため、キャプチャで拾う
document.addEventListener('error', e => {
  const img = e.target;
  if (!(img instanceof HTMLImageElement) || img.dataset.fallbackTried) return;
  const local = _imageFallbacks.get(_imageKey(img.src));
  if (local) {
    img.dataset.fallbackTried = '1';
    img.src = local;
  }
}, true);
