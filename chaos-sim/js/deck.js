'use strict';

let cardMap = {};
let osMapData = { os: [], titles: [], special_rules: [] };
let deck = { name: '', partner: '', cards: [] }; // cards: [{number, count}]

Promise.all([loadJSON('card_map.json'), loadJSON('os_map.json')]).then(([cards, osMap]) => {
  cardMap = cards;
  registerImageFallbacks(cardMap);
  osMapData = osMap;
  populateLoad();
  populateOsList();
});

function populateOsList() {
  const sel = document.getElementById('os-filter');
  const sorted = [...osMapData.os].sort((a,b) => a.name.localeCompare(b.name, 'ja'));
  sel.innerHTML = '<option value="">全OS</option>' + sorted.map(o => `<option value="${o.id}">${o.name}</option>`).join('');
}

function onOsChange() {
  const osId = document.getElementById('os-filter').value;
  const titleSel = document.getElementById('title-filter');
  if (osId !== '') {
    const os = osMapData.os[parseInt(osId)];
    if (os && os.title_ids.length > 1) {
      const titles = os.title_ids.map(tid => osMapData.titles[tid]).sort((a,b) => a.name.localeCompare(b.name, 'ja'));
      titleSel.innerHTML = '<option value="">全作品</option>' + titles.map(t => `<option value="${t.id}">${t.name}</option>`).join('');
      titleSel.style.display = '';
    } else {
      titleSel.style.display = 'none';
      titleSel.value = '';
    }
  } else {
    titleSel.style.display = 'none';
    titleSel.value = '';
  }
  search();
}

function search() {
  const q = document.getElementById('q').value.trim().toUpperCase();
  const osId = document.getElementById('os-filter').value;
  const titleId = document.getElementById('title-filter').value;
  const useSpecial = document.getElementById('special-rules').checked;

  // Build set of allowed title_ids for selected OS
  let allowedTitles = null;
  if (osId !== '') {
    const selectedOsId = parseInt(osId);
    const os = osMapData.os[selectedOsId];
    allowedTitles = new Set(os.title_ids);

    if (useSpecial) {
      // ブシロード（全デッキ混合可能）
      for (const rule of osMapData.special_rules) {
        if (rule.rule === '全デッキ混合可能') {
          for (const oid of rule.os_ids) {
            for (const tid of osMapData.os[oid].title_ids) allowedTitles.add(tid);
          }
        }
        // 混合可能グループ: 選択OSがグループ内なら他も許可
        if (rule.rule === '混合可能' && rule.os_ids.includes(selectedOsId)) {
          for (const oid of rule.os_ids) {
            for (const tid of osMapData.os[oid].title_ids) allowedTitles.add(tid);
          }
        }
        // 同一OS扱い
        if (rule.rule === '同一OS扱い' && rule.os_ids.includes(selectedOsId)) {
          for (const oid of rule.os_ids) {
            for (const tid of osMapData.os[oid].title_ids) allowedTitles.add(tid);
          }
        }
        // 科学アドベンチャー混合
        if (rule.rule === '科学アドベンチャー混合' && rule.os_ids.includes(selectedOsId)) {
          for (const oid of rule.os_ids) {
            for (const tid of osMapData.os[oid].title_ids) allowedTitles.add(tid);
          }
        }
      }
    }
  }

  const results = [];
  for (const [num, info] of Object.entries(cardMap)) {
    if (allowedTitles && !allowedTitles.has(info.title_id)) continue;
    if (titleId !== '' && info.title_id !== parseInt(titleId)) continue;
    if (q && !num.toUpperCase().includes(q) && !(info.name && info.name.toUpperCase().includes(q))) continue;
    results.push({ number: num, ...info });
    if (results.length >= 100) break;
  }
  const el = document.getElementById('results');
  el.innerHTML = results.map(c => `<div class="card-item">
    <img src="${c.image}" loading="lazy">
    <div class="info"><div class="num">${c.number}</div><div class="name">${c.name||''}</div></div>
    <button class="add-btn" onclick="addCard('${c.number}')">+</button>
  </div>`).join('');
}

function addCard(num) {
  const existing = deck.cards.find(c => c.number === num);
  if (existing) { if (existing.count < 4) existing.count++; }
  else deck.cards.push({ number: num, count: 1 });
  renderDeck();
}

function removeCard(num) {
  const i = deck.cards.findIndex(c => c.number === num);
  if (i < 0) return;
  deck.cards[i].count--;
  if (deck.cards[i].count <= 0) deck.cards.splice(i, 1);
  if (deck.partner === num && !deck.cards.find(c => c.number === num)) deck.partner = '';
  renderDeck();
}

function setPartner(num) {
  deck.partner = deck.partner === num ? '' : num;
  renderDeck();
}

function renderDeck() {
  const main = deck.cards.filter(c => !isExtraCard(cardMap, c.number));
  const extra = deck.cards.filter(c => isExtraCard(cardMap, c.number));
  const mainTotal = main.reduce((s,c) => s + c.count, 0);
  const extraTotal = extra.reduce((s,c) => s + c.count, 0);
  document.getElementById('stats').textContent = `メイン: ${mainTotal}/50 | EX: ${extraTotal}/10 | パートナー: ${deck.partner || '未設定'}`;

  const renderSection = (title, cards) => {
    if (!cards.length) return '';
    let html = `<div class="deck-section"><h4>${title} (${cards.reduce((s,c)=>s+c.count,0)})</h4>`;
    for (const c of cards) {
      const info = cardMap[c.number] || {};
      const isP = deck.partner === c.number;
      html += `<div class="card-row">
        <img src="${info.image||''}" loading="lazy">
        <div class="info"><div class="num">${c.number} ${isP?'<span class="partner-mark">★P</span>':''}</div><div class="name">${info.name||''}</div></div>
        <div class="controls">
          <button onclick="removeCard('${c.number}')">−</button>
          <span>${c.count}</span>
          <button onclick="addCard('${c.number}')">+</button>
          <button onclick="setPartner('${c.number}')" title="パートナー指定" style="${isP?'color:#d4a04a':''}">★</button>
        </div>
      </div>`;
    }
    return html + '</div>';
  };
  document.getElementById('deck-list').innerHTML = renderSection('メインデッキ', main) + renderSection('エクストラデッキ', extra);
}

// Save/Load
function saveDeck() {
  const name = document.getElementById('deck-name').value.trim() || 'デッキ' + Date.now();
  deck.name = name;
  const decks = loadDecks();
  const idx = decks.findIndex(d => d.name === name);
  const entry = { name, partner: deck.partner, cards: deck.cards };
  if (idx >= 0) decks[idx] = entry; else decks.push(entry);
  saveDecks(decks);
  populateLoad();
  alert('保存しました');
}

function loadDeck() {
  const sel = document.getElementById('deck-load');
  const name = sel.value;
  if (!name) return;
  const d = loadDecks().find(x => x.name === name);
  if (!d) return;
  deck = { name: d.name, partner: d.partner || '', cards: [...(d.cards||[])] };
  document.getElementById('deck-name').value = d.name;
  renderDeck();
}

function newDeck() {
  deck = { name: '', partner: '', cards: [] };
  document.getElementById('deck-name').value = '';
  document.getElementById('deck-load').value = '';
  renderDeck();
}

function deleteDeck() {
  const name = document.getElementById('deck-name').value.trim();
  if (!name || !confirm(`"${name}" を削除しますか？`)) return;
  saveDecks(loadDecks().filter(d => d.name !== name));
  newDeck();
  populateLoad();
}

function populateLoad() {
  const decks = loadDecks();
  const sel = document.getElementById('deck-load');
  sel.innerHTML = '<option value="">-- 読込 --</option>' + decks.map(d => `<option value="${d.name}">${d.name}</option>`).join('');
}
