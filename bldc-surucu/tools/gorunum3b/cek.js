// 3B görüntüleyiciyi başsız tarayıcıda açıp hazır bakış açılarından PNG görüntü alır.
//   node cek.js <kart_3b.html> <çıktı klasörü>
// Yalnızca ortamda kurulu olan Playwright + Chromium kullanılır; başka bağımlılık yoktur.
const path = require("path");
const { chromium } = require("playwright");

const CEKIM = [
  // dosya adı, görünüm, parçalı mı
  ["3b_genel", "genel", true],
  ["3b_ustten", "ust", true],
  ["3b_alttan", "alt", true],
  ["3b_arkadan", "arka", true],
  ["3b_guc_girisi", "guc", true],
  ["3b_surucu_kati", "surucu", true],
  ["3b_denetleyici", "mcu", true],
  ["3b_bos_kart_ust", "ust", false],
];

(async () => {
  const [html, klasor] = process.argv.slice(2);
  const tarayici = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const sayfa = await tarayici.newPage({ viewport: { width: 1500, height: 900 }, deviceScaleFactor: 2 });
  sayfa.on("console", (m) => { if (m.type() === "error") console.log("tarayıcı hatası:", m.text()); });
  sayfa.on("pageerror", (e) => console.log("sayfa hatası:", e.message));
  await sayfa.goto("file://" + path.resolve(html) + "#cekim");
  await sayfa.waitForFunction("window.KART3B !== undefined", null, { timeout: 60000 });
  for (const [ad, gorunum, parcali] of CEKIM) {
    await sayfa.evaluate(([g, p]) => window.KART3B.goster(g, p), [gorunum, parcali]);
    await sayfa.screenshot({ path: path.join(klasor, ad + ".png") });
    console.log(ad + ".png");
  }
  await tarayici.close();
})().catch((e) => { console.error(e); process.exit(1); });
