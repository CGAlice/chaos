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
