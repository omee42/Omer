// Builds maliyet_analizi.docx: cost-reduction study and assessment of an integrated, code-free motor controller.
// usage: node maliyet_analizi.js
const fs = require('fs');
const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun, Footer, PageNumber, AlignmentType,
  HeadingLevel, LevelFormat, WidthType, ShadingType, BorderStyle, VerticalAlign,
} = require('docx');

const FONT = 'Arial';
const WIDTH = 9638;                       // A4, 2 cm margins
const LINE = { style: BorderStyle.SINGLE, size: 4, color: 'A6A6A6' };
const BORDERS = { top: LINE, bottom: LINE, left: LINE, right: LINE };

// "**bold**" marks inside a string become bold runs
function runs(text, opt = {}) {
  return text.split('**').map((t, i) => new TextRun({ text: t, bold: i % 2 === 1 || opt.bold, font: FONT, size: opt.size || 22, color: opt.color }));
}
const P = (text, opt = {}) => new Paragraph({ children: runs(text, opt), spacing: { after: opt.after ?? 120, line: 288 }, alignment: opt.align });
const H1 = (text, pageBreakBefore = false) => new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore, children: [new TextRun({ text, font: FONT })] });
const H2 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text, font: FONT })] });
const B = (text) => new Paragraph({ children: runs(text), numbering: { reference: 'madde', level: 0 }, spacing: { after: 60, line: 276 } });
let numRef = 0;
const numbered = (items) => { numRef += 1; return items.map(t => new Paragraph({ children: runs(t), numbering: { reference: 'sira' + numRef, level: 0 }, spacing: { after: 60, line: 276 } })); };

function cell(text, w, opt = {}) {
  return new TableCell({
    width: { size: w, type: WidthType.DXA }, borders: BORDERS, verticalAlign: VerticalAlign.CENTER,
    shading: opt.fill ? { type: ShadingType.CLEAR, color: 'auto', fill: opt.fill } : undefined,
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    children: String(text).split('\n').map(t => new Paragraph({ children: runs(t, { size: 20, bold: opt.bold }), spacing: { after: 0, line: 264 } })),
  });
}
function table(widths, head, rows) {
  const total = widths.reduce((a, b) => a + b, 0);
  if (total !== WIDTH) throw new Error(`column widths ${total} != ${WIDTH}`);
  return new Table({
    width: { size: WIDTH, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, cantSplit: true, children: head.map((h, i) => cell(h, widths[i], { fill: 'D9E2F3', bold: true })) }),
      ...rows.map(r => new TableRow({ cantSplit: true, children: r.map((t, i) => cell(t, widths[i])) }))],
  });
}
function note(text, fill = 'FFF2CC') {
  return new Table({
    width: { size: WIDTH, type: WidthType.DXA }, columnWidths: [WIDTH],
    rows: [new TableRow({ children: [new TableCell({
      width: { size: WIDTH, type: WidthType.DXA }, borders: BORDERS, shading: { type: ShadingType.CLEAR, color: 'auto', fill },
      margins: { top: 120, bottom: 120, left: 160, right: 160 },
      children: text.split('\n').map(t => new Paragraph({ children: runs(t, { size: 21 }), spacing: { after: 40, line: 276 } })),
    })] })],
  });
}
const gap = () => new Paragraph({ children: [], spacing: { after: 80 } });


const body = [
  new Paragraph({ children: [new TextRun({ text: 'BLDC Motor Sürücü Kartı', font: FONT, size: 44, bold: true })], spacing: { after: 60 } }),
  new Paragraph({ children: [new TextRun({ text: 'Maliyet Düşürme ve Tümleşik Denetleyici Analizi', font: FONT, size: 34, bold: true, color: '2F5496' })], spacing: { after: 100 } }),
  new Paragraph({ children: [new TextRun({ text: 'Rev J kartına göre  ·  11 Aralık 2026', font: FONT, size: 22, color: '595959' })], spacing: { after: 240 } }),

  H1('1. Sonuç'),
  P('Kartın maliyetini belirgin düşürmenin yolu MOSFET’leri değil **denetleyici tarafını** tek entegrede toplamaktır. Texas Instruments’ın MCF8329HS entegresi (ya da aynı kılıftaki MCT8329A) bizim işi kâğıt üzerinde görüyor ve yazılım gerektirmiyor; kart yaklaşık 186 parçadan 85–95 parçaya, 100 adette kart başına 55–75 USD’den 34–51 USD’ye iner.'),
  P('Ancak bu entegre 60 V’a kadar çalışır ve bizim bara (40–52 V) onun üst bölgesindedir. Sahadan, özel kartlarda entegrenin arızalandığı kayıtlar var. Bu yüzden öneri “hemen geç” değil, **üç adımlı geçiştir**: önce TI’nin deneme kartıyla gerçek motorda deneme, sonra önlemleri içeren yeni kart (Rev K), sonra dayanıklılık testleri.'),
  note('Bu rapordaki entegre özellikleri ve liste fiyatları üreticinin kendi belgelerinden ve sitesinden alındı (Aralık 2026). Kart boyu, parça sayısı ve toplam maliyet tahmindir; yerleşim yapılıp teklif alınmadan kesinleşmez. Forum kayıtlarının tamamı okunamadı (siteye erişim yok); yalnız arama özetleri kullanıldı.'),

  H1('2. Entegre işimizi görür mü?'),
  P('MCF8329HS: sensörsüz alan yönlendirmeli (FOC) kontrolü içinde hazır bulunan, altı dış MOSFET’i süren üç fazlı sürücü. Veri sayfası Mart 2026 tarihli (Kasım 2026’da güncellenmiş). 5 × 4 mm, 36 bacaklı kılıf.'),
  table([2500, 3300, 3838], ['İhtiyacımız', 'Entegrenin sunduğu', 'Değerlendirme'], [
    ['Besleme 40 V, en çok 48 V; fren eşiği 50 V', 'Çalışma 4,5–60 V; mutlak sınır 65 V (40 ms’lik darbelerde 70 V)', '**Yeter, ama pay dar.** Şimdiki sürücüler 100 V’luk. Besleme bacağına ayrıca koruma gerekir'],
    ['500 W, 15 A sürekli, 30 A tepe', 'MOSFET’ler dışarıda; kapı akımı 1 A / 2 A. TI’nin deneme kartı 60 V, 30 A', '**Uygun.** Aynı güç sınıfı'],
    ['Hız potla ayarlanır', 'Analog hız girişi, 0–3 V; 3,3 V çıkışı var (80 mA)', '**Uygun.** Pot doğrudan bağlanır'],
    ['START ve YÖN kontakları', 'SPEED/WAKE, DIR ve BRAKE bacakları', '**Uygun**'],
    ['Hızlı durma', 'Aktif frenleme (enerjiyi baraya basmadan), alt kol freni, aktif yavaşlatma', '**Umut verici, kanıt gerekir.** Gerçek motorda denenmeli'],
    ['Sıkışmada (bıçak takılması) koruma', 'Üç ayrı kilitlenme algılama, akım sınırı, hatadan sonra kendiliğinden yeniden deneme', '**Uygun**'],
    ['Kısa devre koruması', 'Her MOSFET için VDS aşırı akım koruması + şönt aşırı akım koruması', '**Şimdikinden iyi.** Şimdiki kart faz ucunun toprağa kısa devresini göremiyor'],
    ['Sensörsüz kalkış', 'Hizalama, çift hizalama, ilk konum algılama, yavaş ilk çevrim seçenekleri', '**Ayar ister.** Yük altında kalkışta zorlananlar var (bölüm 3). Kırkma makinesi boşta kalkar; yine de denenmeli'],
    ['Devir', 'Elektriksel 2,5 kHz’e kadar', '**Fazlasıyla yeter** (3500 d/dk, 4 kutup çiftinde 233 Hz)'],
    ['MOSFET sıcaklık koruması', 'Yalnız entegrenin kendi sıcaklık koruması; NTC girişi bulunamadı', '**Eksik.** Soğutucuya ucuz bir termik anahtar eklenmeli'],
    ['Ürün güvenliği', 'UL 60730-1 tanınmış sürümü var (MCF8329HSUL): kilitli rotor, aşırı yük, faz kopması', '**Artı.** Şimdiki tasarımda bunların hepsi yazılıma kalıyordu'],
    ['Yazılım', 'Gerekmez; ayarlar I2C ile yüklenir ve entegrenin belleğinde kalır', '**En büyük kazanç.** Şimdiki kartın yazılımı yok'],
  ]),
  gap(),
  P('**Hesapla çıkan bir kural:** entegre çalışırken 30 mA’e kadar akım çeker. Bunu 48 V’tan kendi içinde düşürürse yaklaşık 1,4 W, kapı sürme kaybıyla birlikte yaklaşık 1,9 W ısınır; kılıfın ısıl direnci 37,7 °C/W olduğundan 60 °C ortamda jonksiyon 130 °C’yi geçer. TI’nin deneme kartındaki gibi **dış bir küçük MOSFET (GCTRL bacağı) şarttır**; o zaman ısı yaklaşık 1,1 W’a, sıcaklık yaklaşık 100 °C’ye iner.'),

  H1('3. Bu entegreyle yapılmış örnekler ve sahadan kayıtlar'),
  H2('Üreticinin örnekleri'),
  B('**TI deneme kartı (MCF8329HSEVM):** 4,5–60 V, en çok 30 A. Altı adet 60 V’luk MOSFET (CSD18536KTT), 5 mΩ tek şönt ve besleme için GCTRL’ye bağlı dış MOSFET kullanıyor. Bizim güç sınıfımızla aynı.'),
  B('**Hedef uygulamalar (veri sayfası ve kart kılavuzu):** akülü bahçe ve el aletleri, akülü süpürge, çim biçme makinesi, fan, pompa. Kırkma makinesi bu aileye yakın: akülü el aleti sınıfı.'),
  B('**Hazır bir 48 V / 500 W başvuru tasarımı bulunamadı.** TI’nin bu entegre için yayımladığı ayrı bir örnek kart tasarımına rastlamadım; dayanak deneme kartıdır.'),
  H2('Kullanıcı forumundaki kayıtlar (TI E2E)'),
  table([3300, 3300, 3038], ['Kayıt', 'Ne olmuş', 'Bizim için anlamı'],
    [
    ['Yaprak toplama makinesi için özel kart (MCF8329A)', 'Denemelerde **7 entegre arızalanmış**; kalkışta, motor ölçümünde ve çalışırken, kabaca beş denemede bir. Görülen hatalar: GVDD düşük gerilim, BST düşük gerilim, aşırı sıcaklık. Okuyabildiğim özette kök neden yazmıyor', 'Kendi kartını yapanların başına gelen şey. Aşırı sıcaklık hatası, yukarıdaki ısı hesabıyla uyumlu. Yerleşim ve besleme düzeni TI’nin kartına sadık kalınmalı'],
    ['Kardeş entegrenin deneme kartı (MCT8329EVM), besleme 48 V’un üstünde', 'Kart hasar görmüş. TI’nin açıklaması: VREG boşta kalınca GCTRL bacağı sınırını aşmış; çözüm bir direncin sökülmesi / atlama telinin yerinin değişmesi', '**Doğrudan bizim gerilimimiz.** VREG–GCTRL bağlantısı 48–52 V’ta özenle yapılmalı'],
    ['Yük altında kalkış (MCF8329EVM)', 'Motor boşta dönüyor, yük takılınca kalkamıyor ya da dur-kalk yapıyor. TI’nin önerisi: kalkış yöntemi, hizalama akımı ve açık çevrim ivmesi ayarları', 'Ayar işi; kırkma makinesinde kalkış yükü küçük. Denemede bakılacak'],
    ['Yük altında kararsızlık (MCF8329EVM)', 'Hız çevrimi kazançları düşükken küçük yükte motor duruyor, yüksek yükte akım salınıyor. Öneri: motor değerleri ölçülüp kazançların doğru kurulması', 'Bıçak yükü ani değişir; hız çevrimi gerçek makinede ayarlanmalı'],
    ['Kapı sürücü hataları (MCT8329A)', 'Bir kullanıcıda MOSFET’ler üst-alt çift hâlinde yanmış; çapraz iletimden şüphelenilmiş. Özette sonuç yok', 'Ölü zaman ve kapı dirençleri veri sayfasına göre seçilmeli, osiloskopla doğrulanmalı'],
  ]),
  gap(),
  P('**Bu kayıtlardan çıkan sonuç:** entegre çalışıyor ve üretici onu bizim güç sınıfında deniyor; ama “tak-çalıştır” değil. Arızaların ortak yönü özel kart, yüksek gerilim ve ayar. Üçü de önlenebilir, ama denemeden satışa çıkılmaz.'),

  H1('4. Riskler ve önlemler'),
  table([2700, 1300, 5638], ['Risk', 'Derece', 'Önlem'], [
    ['Gerilim payı: bara 40–52 V, entegre sınırı 60 / 65 V', 'Orta', 'Entegrenin besleme bacağına seri direnç + kendi küçük TVS’i; bara aşırı gerilim koruması 55 V’a kurulur; MOSFET’ler yine 100 V’luk kalır'],
    ['Entegrenin kendi ısısı (48 V’ta)', 'Orta', 'GCTRL’ye bağlı dış MOSFET (TI’nin kartındaki gibi); entegrenin altında ısı geçiş delikleri'],
    ['VREG / GCTRL bağlantı hatası (48 V üstü hasar kaydı)', 'Orta', 'TI’nin deneme kartı şeması birebir alınır; ilk kartta gerilimler ölçülür'],
    ['Anahtarlama sıçramaları (SHx, GVDD, BST bacakları)', 'Orta', 'Kısa kapı çevrimleri, kapı dirençleri, her yarım köprüde seramik kondansatör, boş snubber yerleri (şimdiki kartta var)'],
    ['Aktif frenleme yetmezse', 'Düşük', 'İlk kartta fren devresinin yeri boş bırakılır; gerekirse takılır'],
    ['Yük altında kalkış / ani yükte senkron kaybı', 'Orta', 'Deneme kartıyla gerçek makinede ayar; FOC yetmezse aynı karta trapez sürümü (MCT8329A) takılır'],
    ['MOSFET aşırı ısınması görülmüyor', 'Düşük', 'Soğutucuya termik anahtar (START hattını keser)'],
    ['Tek üretici, yeni parça', 'Düşük–orta', 'Aynı kılıfta üç sürüm var (HS, A, MCT); stok takibi'],
    ['Üretimde ayar yükleme adımı', 'Düşük', 'Kartta 4 uçlu I2C bağlantısı; her karta aynı ayar dosyası yüklenir'],
  ]),

  H1('5. Seçeneklerin karşılaştırması'),
  table([1900, 1900, 1946, 1946, 1946], ['', 'A · Şimdiki (Rev J)', 'B · Yazılımsız TI entegresi', 'C · ST STSPIN32G4', 'D · DRV8300 + ucuz işlemci'], [
    ['İçerik', 'İşlemci + 3 sürücü + 12 V dönüştürücü + regülatör', 'Hepsi tek entegrede, kontrol hazır', 'İşlemci + sürücü + besleme tek kılıfta', '3 sürücü tek entegrede, küçük işlemci'],
    ['Gerilim sınırı', '100 V', '60 V', '75 V', '100 V'],
    ['Yazılım', '**Gerekir, yok**', '**Gerekmez**', 'Gerekir (ST’nin aracı üretir)', 'Gerekir'],
    ['Malzeme kazancı (100 adet)', '–', '≈ 10–13 USD; fren kalkarsa ≈ 16–19 USD', '≈ 5–6 USD', '≈ 5–7 USD (işlemci fiyatı doğrulanmadı)'],
    ['Parça sayısı', '186', '≈ 85–95', '≈ 150', '≈ 165'],
    ['Entegre fiyatı', '–', '1,61 USD (HS), 2,02 (MCT), 2,46 (A); 1000 adet', '≈ 3,5 USD (260 adet)', 'DRV8300: 0,30–0,65 USD (1000 adet)'],
    ['Başlıca risk', 'Yazılımın sıfırdan yazılıp sahada denenmesi', 'Gerilim payı, ayar, davranış sabit', 'Yazılım', 'Yazılım'],
  ]),
  gap(),
  P('A, C ve D’nin ortak sorunu yazılımdır: sensörsüz kalkış, korumalar ve frenleme sıfırdan yazılıp gerçek makinede denenmek zorunda. Bu, B’nin gerilim payı riskinden daha büyük ve daha pahalı bir risktir. B’de kontrol algoritması üreticinin, bizim işimiz ayar ve donanım önlemleridir.'),

  H1('6. Kalem kalem maliyet düşürme'),
  table([2700, 1500, 1200, 4238], ['Değişiklik', 'Kazanç (100 adet)', 'Risk', 'Not'], [
    ['Denetleyiciyi tek entegrede toplamak (B)', '10–13 USD', 'Orta', 'Bölüm 4’teki önlemlerle'],
    ['Fren devresini kaldırmak (aktif frenleme)', '5–6,5 USD + 20 mm kart', 'Kanıt gerekir', 'İlk kartta yeri boş kalır'],
    ['Üç şönt yerine tek şönt', 'B’nin içinde', 'Düşük', 'Entegre tek şöntle çalışır'],
    ['MOSFET’leri yüzey montaja çevirmek (5 × 6 mm)', 'Parçada yok; dizgide ve montajda var', 'Düşük–orta', 'Altı izolasyon pedi, vida ve elle lehim kalkar; ısı kartın altındaki tek bir plakaya verilir. Ped delinmesi kaynaklı kısa devre riski de kalkar'],
    ['Daha ucuz MOSFET (6,4 mΩ; TI listesinde 0,57 USD, şimdiki sınıf 1,10–1,18 USD)', '≈ 3 USD', 'Orta', 'Isı yaklaşık %40 artar. Aynı ayak izine oturur: önce 4,9 mΩ ile başlanır, sıcaklık ölçülünce karar verilir'],
    ['Ters bağlantı MOSFET’ini ucuzlatmak (2,4 mΩ, TI listesinde 1,83 USD)', '≈ 1,5 USD', 'Düşük', 'Kayıp 0,9 W’tan yaklaşık 1,1 W’a çıkar'],
    ['Kartın kısalması', '1–3 USD', 'Düşük', '180 mm’den yaklaşık 125–145 mm’ye'],
    ['Dizgi (parça sayısı yarıya iner)', '2–3,5 USD', 'Düşük', ''],
    ['Bara kondansatörleri (4 adet)', '–', '–', '**Dokunulmamalı.** Dalgalanma akımı payı zaten %75; azaltmak ömrü kısaltır'],
    ['Klemens, TVS, giriş korumaları', '–', '–', '**Dokunulmamalı.** Sahada kablo hatasına karşı duran parçalar'],
    ['2 oz bakır, 4 katman', '–', '–', '**Dokunulmamalı.** 15 A yolları ve toprak düzlemi'],
  ]),

  H1('7. Beklenen maliyet'),
  table([3038, 2200, 2200, 2200], ['100 adet, kart başına', 'Şimdiki (Rev J)', 'B, fren devresi durur', 'B, fren devresi kalkar'], [
    ['Malzeme', '44–58 USD', '33–46 USD', '27–40 USD'],
    ['PCB', '5,5–8,5 USD', '4,5–7 USD', '3,8–6 USD'],
    ['Dizgi', '5,5–9 USD', '3,5–6 USD', '3–5,5 USD'],
    ['**Toplam**', '**55–75 USD**', '**41–59 USD**', '**34–51 USD**'],
  ]),
  gap(),
  P('Ucuz MOSFET ve ucuz ters bağlantı MOSFET’i de uygulanırsa 4–5 USD daha düşer (30–47 USD). Soğutucu, kutu, dış sigorta, kargo ve gümrük bu toplamların dışındadır.'),
  P('**Piyasa düzeyi:** pazar yerlerinde 48 V 500 W basit elektrikli bisiklet sürücüleri 15–30 USD’ye, sensörsüz çalışabilen çift modlular 50–80 USD’ye, endüstriyel sınıf 48 V 500 W sürücüler 95 USD dolayında listeleniyor (ilan fiyatları, doğrulanmış satış değil). 34–51 USD’lik maliyetle endüstriyel sınıfın altında fiyat verilebilir; en ucuz bisiklet sürücüleriyle fiyat yarışına girilemez, onların karşısında koruma ve dayanıklılık satılır.'),

  H1('8. Önerilen yol'),
  ...numbered([
    '**Deneme kartı ve gerçek motor.** TI’nin deneme kartı alınır, kırkma makinesinin motoru ve mümkünse makinenin kendisi bağlanır. Bakılacaklar: kalkış (soğuk ve sıcak), bıçak yükünde hız tutma, bıçak sıkıştırma, aktif frenlemeyle duruş süresi ve bara gerilimi, 48 V beslemede entegre sıcaklığı. TI’nin ayar programı bilgisayara kurulmadan önce güvenlik açısından incelenir.',
    '**Rev K kartı.** Deneme olumluysa kart bu entegreye göre yeniden tasarlanır: bölüm 4’teki önlemler, fren devresi için boş yer, FOC ve trapez sürümlerinin ikisine uyan ayak izi, yüzey montaj MOSFET’ler.',
    '**Dayanıklılık denemeleri (satıştan önce).** En az 5 kartta: 52 V’ta sürekli çalışma, art arda 1000 kalkış-duruş, 100 sıkıştırma, ters bağlantı, faz kısa devresi, 60 °C ortamda tam yük. Bir kart bile arızalanırsa kök neden bulunmadan satışa çıkılmaz.',
  ]),
  P('Deneme olumsuz çıkarsa geri dönüş yolu C seçeneğidir (ST STSPIN32G4): şimdiki işlemcimizle aynı çekirdek, 75 V sınır, daha küçük kazanç ve yazılım gerekir.'),

  H1('9. Kaynaklar'),
  B('TI MCF8329HS veri sayfası (SLLSG20A, Mart 2026 / Kasım 2026): ti.com/lit/ds/symlink/mcf8329hs.pdf'),
  B('TI MCF8329A veri sayfası (SLLSFQ7) ve MCT8329A veri sayfası: ti.com/product/MCF8329A, ti.com/product/MCT8329A'),
  B('TI MCF8329HS deneme kartı kılavuzu (SLVUDK0, Aralık 2025) ve MCF8329A ayar kılavuzu (SLLU374)'),
  B('TI liste fiyatları (1000 adet): ti.com ürün sayfaları (MCF8329HS, MCT8329A, DRV8300, CSD19531Q5A, CSD19532Q5B, CSD19535KCS, CSD19536KTT, LM5109B, LM5017, LM5050-1)'),
  B('TI E2E forum kayıtları: 1696903 (7 entegre arızası), MCT8329EVM’de 48 V üstü hasar kaydı (arama özetinden; büyük olasılıkla 1272926), 1322506 (yük altında kalkış), 1324478 (yük altında kararsızlık), 1294046 (kapı sürücü hataları)'),
  B('ST STSPIN32G4 ürün sayfası ve LCSC fiyatı; pazar yeri ilanları (Walmart, eBay, Newegg) piyasa düzeyi için'),
];

const numbering = { config: [
  { reference: 'madde', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
  ...[1, 2, 3].map(n => ({ reference: 'sira' + n, levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 360 } } } }] })),
] };

const doc = new Document({
  creator: 'BLDC sürücü projesi', title: 'BLDC Motor Sürücü Kartı - Maliyet Düşürme ve Tümleşik Denetleyici Analizi',
  styles: {
    default: {
      document: { run: { font: FONT, size: 22 } },
      heading1: { run: { font: FONT, size: 30, bold: true, color: '1F3864' }, paragraph: { spacing: { before: 320, after: 140 }, keepNext: true } },
      heading2: { run: { font: FONT, size: 24, bold: true, color: '2F5496' }, paragraph: { spacing: { before: 200, after: 100 }, keepNext: true } },
    },
  },
  numbering,
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [
      new TextRun({ text: 'BLDC motor sürücü kartı – Maliyet ve tümleşik denetleyici analizi        sayfa ', font: FONT, size: 16, color: '7F7F7F' }),
      new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: '7F7F7F' })] })] }) },
    children: body,
  }],
});

Packer.toBuffer(doc).then(buf => {
  const out = path.join(__dirname, 'maliyet_analizi.docx');
  fs.writeFileSync(out, buf);
  console.log('wrote', out, buf.length, 'bytes');
});
