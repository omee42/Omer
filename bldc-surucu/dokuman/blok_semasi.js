// Draws the block diagram used in calisma_mantigi.docx  ->  blok_semasi.png      usage: node blok_semasi.js
const { chromium } = require('playwright');
const path = require('path');

const W = 1500, H = 800;
const C = { pwr: ['#FCE9D9', '#B5541C'], drv: ['#E4EEF8', '#2B5F93'], mcu: ['#E6F2E6', '#2F7039'], io: ['#F3F3F3', '#555555'] };
let s = '';
function box(x, y, w, h, kind, title, lines) {
  const [fill, stroke] = C[kind];
  s += `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="8" fill="${fill}" stroke="${stroke}" stroke-width="2"/>`;
  s += `<text x="${x + w / 2}" y="${y + 26}" text-anchor="middle" font-weight="700" font-size="18">${title}</text>`;
  (lines || []).forEach((l, i) => { s += `<text x="${x + w / 2}" y="${y + 50 + i * 21}" text-anchor="middle" font-size="15" fill="#333">${l}</text>`; });
}
function arrow(pts, label, lx, ly, color = '#333', anchor = 'middle') {
  s += `<polyline points="${pts.map(p => p.join(',')).join(' ')}" fill="none" stroke="${color}" stroke-width="2.5" marker-end="url(#a${color.slice(1)})"/>`;
  if (label) s += `<text x="${lx}" y="${ly}" text-anchor="${anchor}" font-size="15" fill="${color}" font-weight="600">${label}</text>`;
}
const P = '#B5541C', D = '#2B5F93', M = '#2F7039', G = '#555555';
// power row
box(20, 40, 135, 90, 'pwr', '40 V DC giriş', ['J1 klemensi']);
box(180, 40, 145, 90, 'pwr', 'Sigorta', ['F1 · 20 A', '≥ 58 V DC']);
box(350, 40, 180, 90, 'pwr', 'İdeal diyot', ['ters besleme koruması', 'Q7 + U7']);
box(555, 40, 235, 90, 'pwr', 'Bara (VBUS)', ['TVS SMCJ48A', '4 × 1000 µF / 63 V']);
box(880, 40, 300, 140, 'pwr', '3 yarım köprü', ['6 × MOSFET (100 V, 4,5 mΩ)', '3 × şönt 2 mΩ (alt kolda)', 'faz gerilimi bölücüleri']);
box(1310, 60, 170, 100, 'pwr', 'Motor', ['J2 · J3 · J4', 'U · V · W']);
arrow([[155, 85], [175, 85]], '', 0, 0, P); arrow([[325, 85], [345, 85]], '', 0, 0, P); arrow([[530, 85], [550, 85]], '', 0, 0, P);
arrow([[790, 85], [874, 85]], '40 V güç', 832, 75, P); arrow([[1180, 110], [1304, 110]], '3 faz', 1242, 100, P);
// supplies
box(555, 220, 235, 80, 'drv', '12 V düşürücü', ['LM5017 · 12,1 V']);
box(880, 250, 240, 80, 'drv', '3 × kapı sürücü', ['LM5109B + bootstrap']);
box(555, 370, 235, 70, 'drv', '3,3 V regülatör', ['LDL1117S33']);
arrow([[672, 130], [672, 214]], '', 0, 0, P);
arrow([[790, 260], [874, 280]], '12 V', 832, 256, D);
arrow([[672, 300], [672, 364]], '', 0, 0, D);
arrow([[1000, 250], [1000, 186]], 'kapı sürme', 990, 224, D, 'end');
// processor
box(480, 510, 700, 150, 'mcu', 'İşlemci  STM32G431RBT6', ['TIM1: 6 PWM çıkışı (20 kHz, ölü zamanlı)',
  '3 dahili op-amp + 3 karşılaştırıcı: akım ölçümü ve aşırı akım', 'ADC: faz gerilimleri (BEMF), bara gerilimi, sıcaklık, pot', 'yazılım: komütasyon, hız, korumalar']);
arrow([[672, 440], [672, 504]], '3,3 V', 682, 478, D, 'start');
arrow([[960, 510], [960, 336]], '6 × PWM', 950, 430, M, 'end');
arrow([[1150, 186], [1150, 504]], '', 0, 0, G);
s += `<text x="1162" y="400" font-size="15" fill="${G}" font-weight="600">3 × akım (şönt)</text>`;
s += `<text x="1162" y="421" font-size="15" fill="${G}" font-weight="600">3 × faz gerilimi (BEMF)</text>`;
s += `<text x="1162" y="442" font-size="15" fill="${G}" font-weight="600">bara gerilimi · NTC sıcaklık</text>`;
// user side
box(20, 470, 300, 80, 'io', 'Hız potansiyometresi', ['J7 · 10 kΩ · korumalı giriş']);
box(20, 580, 300, 100, 'io', 'START ve YÖN', ['J8 · kuru kontak (GND’ye)', 'kart üstü START düğmesi']);
arrow([[320, 510], [400, 510], [400, 560], [474, 560]], '', 0, 0, G);
arrow([[320, 630], [400, 630], [400, 610], [474, 610]], '', 0, 0, G);
box(1260, 520, 220, 60, 'io', 'LED’ler', ['güç · durum · arıza']);
box(1260, 610, 220, 60, 'io', 'UART J5 · SWD J6', ['izleme · programlama']);
arrow([[1180, 550], [1254, 550]], '', 0, 0, G); arrow([[1180, 640], [1254, 640]], '', 0, 0, G);
s += `<polyline points="1254,640 1180,640" fill="none" stroke="${G}" stroke-width="2.5" marker-end="url(#a555555)"/>`;
// legend
[['pwr', 'güç devresi (40 V)'], ['drv', 'besleme ve sürücü'], ['mcu', 'kumanda (işlemci)'], ['io', 'kullanıcı bağlantıları']].forEach(([k, t], i) => {
  s += `<rect x="${480 + i * 235}" y="730" width="22" height="22" rx="4" fill="${C[k][0]}" stroke="${C[k][1]}" stroke-width="2"/>`;
  s += `<text x="${510 + i * 235}" y="747" font-size="15" fill="#333">${t}</text>`;
});
const markers = [P, D, M, G].map(c => `<marker id="a${c.slice(1)}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${c}"/></marker>`).join('');
const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" font-family="Liberation Sans, Arial, DejaVu Sans, sans-serif"><defs>${markers}</defs><rect width="${W}" height="${H}" fill="#fff"/>${s}</svg>`;
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 2 });
  await p.setContent(`<body style="margin:0">${svg}</body>`);
  await p.screenshot({ path: path.join(__dirname, 'blok_semasi.png') });
  await b.close();
})();
