// Builds calisma_mantigi.docx (operating principle of the board, Rev J).
// The figures quoted here come from uretim/denetim_raporu.txt - update both when the design changes.
// usage: node blok_semasi.js && node calisma_mantigi.js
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
  new Paragraph({ children: [new TextRun({ text: 'Çalışma Mantığı', font: FONT, size: 36, bold: true, color: '2F5496' })], spacing: { after: 100 } }),
  new Paragraph({
    children: [new TextRun({ text: '500 W  ·  40 V DC  ·  3 faz  ·  sensörsüz  ·  Rev J  ·  11 Aralık 2026', font: FONT, size: 22, color: '595959' })],
    border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: '2F5496', space: 6 } }, spacing: { after: 200 },
  }),
  note('**Bu belgenin durumu.** Belge, kartın hangi mantıkla çalışacak şekilde tasarlandığını anlatır. Kart henüz üretilip denenmemiştir ve işlemci yazılımı henüz yazılmamıştır.\n'
    + '“Yazılım … yapar” diye anlatılan her iş, donanımın buna göre kurulduğu ve yazılımın yapması gereken iştir. Verilen gerilim, akım ve sıcaklık değerleri hesap sonucudur; ilk prototipte ölçülerek doğrulanmalıdır.'),
  gap(),

  H1('1. Kart ne yapar'),
  P('Kart, 40 V DC beslemeyi alır ve altı MOSFET’ten oluşan üç fazlı bir köprüyle motorun üç sargısına sırayla uygular. Fırçasız motorda fırça ve kolektörün yaptığı “sargı değiştirme” işini bu köprü elektronik olarak yapar.'),
  P('Motorda konum sensörü yoktur. Kart, rotorun nerede olduğunu o anda akım verilmeyen sargıda oluşan gerilimden (zıt EMK, kısaca **BEMF**) anlar ve bir sonraki sargıya ne zaman geçeceğine buna göre karar verir.'),
  P('Devir, sargılara uygulanan gerilimin 20 kHz’lik darbe genişliği (**PWM**) değiştirilerek ayarlanır. İstenen devir bir potansiyometreden okunur; çalıştırma ve yön seçimi iki kuru kontakla yapılır.'),
  new Paragraph({
    alignment: AlignmentType.CENTER, spacing: { before: 120, after: 60 },
    children: [new ImageRun({ type: 'png', data: fs.readFileSync(path.join(__dirname, 'blok_semasi.png')), transformation: { width: 640, height: 341 },
      altText: { title: 'Blok şeması', description: 'Kartın blok şeması: güç yolu, beslemeler, işlemci ve kullanıcı bağlantıları', name: 'blok' } })],
  }),
  P('Şekil 1 – Kartın blokları ve aralarındaki işaretler', { align: AlignmentType.CENTER, size: 19, color: '595959', after: 200 }),

  H1('2. Bloklar ve görevleri'),
  table([2000, 2838, 4800], ['Blok', 'Parçalar', 'Görevi'], [
    ['Giriş ve bara', 'J1, D1 (TVS SMCJ48A), C1–C4 (4 × 1000 µF / 63 V)', 'Beslemeyi alır, gerilim darbelerini sınırlar, köprünün çektiği darbeli akımı kondansatörlerden karşılar. **Kartta sigorta yoktur**; sigorta besleme hattına konur.'],
    ['Ters besleme koruması (ideal diyot)', 'Q7 (IPT015N10N5, 100 V, 1,5 mΩ), U7 (LM5050-1), D15–D17, R70, C79, C80', 'Besleme doğru bağlıyken Q7 iletimdedir; akım 1,5 mΩ’luk bir yoldan geçer. + ve – ters bağlanırsa Q7 kapalı kalır: karta akım girmez, hiçbir parça zarar görmez.'],
    ['Fren devresi', 'Q8 (Si4190ADY), R80 ve R81 (2 × 8,2 Ω, 7 W tel sargılı), D21, U8 (LM5109B)', 'Motor frenlerken bara 50 V’u geçerse dirençleri baraya bağlar; frenleme enerjisi ısıya döner. Eşiği işlemcinin içindeki karşılaştırıcı izler.'],
    ['12 V düşürücü', 'U2 (LM5017), L1 (220 µH)', '40 V’tan kapı sürücüler için 12,1 V üretir. Bara 20,1 V’u geçince çalışır, 18,1 V’un altında durur.'],
    ['3,3 V regülatör', 'U3 (LDL1117S33), FB1', '12 V’tan işlemci için 3,3 V üretir. Analog ölçüm beslemesi ferrit (FB1) üzerinden ayrılır.'],
    ['İşlemci', 'U1 (STM32G431RBT6), 8 MHz kristal', 'PWM üretir, akım ve gerilimleri ölçer, komütasyon anını bulur, korumaları işletir.'],
    ['Kapı sürücüler', 'U4, U5, U6 (LM5109B)', 'İşlemcinin 3,3 V’luk PWM işaretini MOSFET kapısını sürecek 12 V’luk, 1 A’lik darbeye çevirir. Üst MOSFET’i bootstrap kondansatörüyle sürer.'],
    ['Güç köprüsü', 'Q1–Q6 (IPP045N10N3 G, 100 V, 4,5 mΩ)', 'Her faz için bir üst, bir alt MOSFET. Faz ucunu +40 V’a ya da GND’ye bağlar.'],
    ['Akım ölçümü', 'R37, R47, R57 (2 mΩ şönt), işlemcinin dahili op-amp’ları', 'Her fazın alt kolundan geçen akımı ölçer; aşırı akımda PWM’i donanımsal olarak kestirir.'],
    ['Faz gerilimi (BEMF)', 'Faz başına 39 kΩ / 2,2 kΩ bölücü, BAT54S kıskaç', 'Faz gerilimini işlemcinin ölçebileceği düzeye indirir; sensörsüz konum algılamada kullanılır.'],
    ['Kumanda girişleri', 'J7 (pot), J8 (START, YÖN), SW1', 'Hız ayarı, çalıştırma ve yön. Girişler yanlış bağlantıya (+30 V) dayanacak şekilde korunmuştur.'],
    ['Gösterge ve servis', 'D2–D4 (LED), J5 (UART), J6 (SWD)', 'Güç / durum / arıza göstergesi, izleme ve programlama bağlantıları.'],
  ]),
  gap(),

  H1('3. Enerji yolu ve beslemeler'),
  P('Besleme J1 klemensinden girer, Q7 ideal diyodundan geçer, **VBUS** barasına ulaşır. Baradaki dört kondansatör, köprünün 20 kHz’te çektiği darbeli akımı karşılar; besleme kablosu yalnızca ortalama akımı taşır (500 W mil gücünde 40 V’ta yaklaşık 14,7 A).'),
  P('TVS diyodu (D1) 48 V’a kadar hiçbir şey yapmaz, 53,3–58,9 V arasında iletime geçer ve kısa süreli gerilim darbelerini en çok 77,4 V’ta tutar. Bu yüzden karttaki bütün güç parçaları 100 V’luktur. TVS sürekli bir aşırı gerilimi karşılayamaz; yalnızca darbeler içindir.'),
  H2('Ters besleme koruması (Rev C’de eklendi)'),
  P('Q7, artı hattına seri bağlı bir MOSFET’tir; kaynak ucu giriş klemensi tarafında, akaç ucu baradadır. U7 denetleyicisi Q7’nin iki ucu arasındaki gerilimi ölçer ve kapıyı buna göre sürer:'),
  B('**Doğru bağlantı:** enerji verildiği anda akım önce Q7’nin gövde diyodundan geçer ve barayı doldurur. U7 çalışmaya başlar, kapıyı girişin 9–14 V üstüne çıkarır ve Q7 tam iletime geçer. Tam yükte (16 A) Q7 üzerinde 1 W’tan az ısı oluşur; soğutucu gerekmez. Aynı işi bir diyot yapsaydı yaklaşık 9 W harcardı.'),
  B('**Ters bağlantı (+ ve – yer değiştirmiş):** Q7’nin kaynak ucu eksiye gider. U7’nin GND bacağı D15 üzerinden girişi izler, D16 onu kartın GND’sinden ayırır; kapı kaynakla aynı gerilimde kalır ve Q7 açılmaz. Gövde diyodu da ters yönde olduğundan karta akım girmez. Bara 0 V’ta kalır (D17 onu –0,3 V’un altına indirmez), 12 V ve 3,3 V oluşmaz, LED’ler yanmaz. Bağlantı düzeltilince kart normal çalışır; sigorta atmaz, parça değişmez.'),
  B('**Bara girişten yüksekse (frenleme ya da besleme kesilmesi):** U7, Q7’yi bir mikrosaniyeden kısa sürede kapatır. Baradaki enerji kaynağa geri akamaz; bu yüzden frenleme enerjisini kart üzerindeki kondansatörler ve fren devresi alır (bölüm 10).'),
  note('**Sınır:** koruma 100 V’luk parçalarla yapılmıştır. Kart çalışırken besleme çıkarılıp bara kondansatörleri boşalmadan hemen ters takılırsa Q7 üzerinde bara gerilimi ile ters giriş geriliminin toplamı oluşur (40 V’ta 80 V, 48 V’ta 96 V). Bu değer sınırın içindedir ama pay azdır; 48 V’un üstünde besleme kullanılmamalıdır.'),
  gap(),
  P('12 V düşürücü baradan beslenir ve kapı sürücüleri besler. 3,3 V regülatör 12 V’tan beslenir. Sıra şöyledir: bara yükselir → 20,1 V’ta 12 V oluşur → 3,3 V oluşur → işlemci çalışmaya başlar.'),
  note('**Enerji verilirken ve reset sırasında köprü kapalıdır.** İşlemci çalışmaya başlayana kadar PWM bacakları boştadır. Altı sürücü girişinin her biri 10 kΩ ile GND’ye çekili olduğundan sürücüler “kapalı” komutu görür; ayrıca her MOSFET’in kapısı 10 kΩ ile kendi kaynağına bağlıdır. Yazılım komut vermeden hiçbir MOSFET iletime geçemez.', 'E2EFDA'),
  gap(),

  H1('4. Motorun döndürülmesi'),
  H2('4.1 Yarım köprü'),
  P('Her faz ucu iki MOSFET’in ortasına bağlıdır. Üst MOSFET iletimdeyken faz ucu +40 V’a, alt MOSFET iletimdeyken 2 mΩ’luk şönt üzerinden GND’ye bağlanır. İkisi de kapalıyken faz ucu boştadır.'),
  P('Aynı fazın üst ve alt MOSFET’i aynı anda iletime geçerse bara kısa devre olur. LM5109B sürücüde buna karşı bir kilit yoktur; bu güvenlik yazılımdadır: işlemcinin zamanlayıcısı (TIM1) bir MOSFET’i kapatıp diğerini açmadan önce en az **500 ns ölü zaman** bırakır. 10 Ω kapı direnciyle MOSFET’in kapanması yaklaşık 300 ns sürdüğü için bu pay yeterlidir.'),
  P('**Snubber yeri (Rev E):** her fazda, faz ucundan GND’ye bir direnç ve bir kondansatör için kartta boş yer vardır (R39 + C45, R49 + C55, R59 + C65). Bu parçalar **takılmaz**. Tasarım, anahtarlama anında faz ucundaki gerilim sıçramasını 20 V kabul eder; bu değer prototipte osiloskopla ölçülür. Sıçrama daha büyük çıkarsa ya da EMC deneyinde çınlama sorun olursa parçalar, ölçülen çınlama frekansına göre hesaplanan değerlerle takılır; kartın yeniden çizilmesi gerekmez.'),
  H2('4.2 Altı adımlı komütasyon'),
  P('Her an iki sargıdan akım geçer, üçüncüsü boştadır. Rotor 60 elektriksel derece döndükçe bir sonraki adıma geçilir; altı adım bir elektriksel turu tamamlar.'),
  table([1238, 2100, 2100, 2100, 2100], ['Adım', '+40 V’a bağlanan (PWM)', 'GND’ye bağlanan', 'Boşta olan (BEMF ölçülür)', 'Akım yolu'], [
    ['1', 'U', 'V', 'W', 'U → V'], ['2', 'U', 'W', 'V', 'U → W'], ['3', 'V', 'W', 'U', 'V → W'],
    ['4', 'V', 'U', 'W', 'V → U'], ['5', 'W', 'U', 'V', 'W → U'], ['6', 'W', 'V', 'U', 'W → V'],
  ]),
  gap(),
  P('Bu belge, en yalın yöntem olan altı adımlı (trapez) sürüşü anlatır. Kartta üç fazın akımı ayrı ayrı ölçüldüğü için aynı donanım sinüs akımlı vektör kontrolüne (FOC) de uygundur; o yöntemde rotor konumu faz gerilimlerinden değil, ölçülen akımlardan hesaplanır. Hangi yöntemin kullanılacağı yazılım aşamasında seçilir; kartta değişiklik gerekmez.'),
  P('**Yön:** adımlar 1 → 6 sırasıyla uygulanırsa motor bir yöne, 6 → 1 sırasıyla uygulanırsa ters yöne döner. YÖN girişi yalnızca bu sırayı seçer; yazılım yön değişikliğini motor durduktan sonra uygulamalıdır.'),
  H2('4.3 Devir ayarı'),
  P('“+40 V’a bağlanan” faz sürekli bağlı tutulmaz; 20 kHz’te açılıp kapatılır. Açık kalma oranı (doluluk) %50 ise motor ortalama 20 V görür. Fırçasız motorun boştaki devri uygulanan ortalama gerilimle doğru orantılıdır; dolayısıyla doluluk oranı devri belirler.'),
  P('PWM’in kapalı kaldığı sürede aynı fazın alt MOSFET’i iletime sokulur (tamamlayıcı PWM). Böylece sargı akımı MOSFET’in gövde diyodu yerine kanalından akar (daha az ısı) ve bootstrap kondansatörü her periyotta tazelenir.'),
  P('Yazılım pot gerilimini hedef doluluk oranına çevirir ve bu hedefe bir rampa ile yaklaşır. Rampa, kalkışta akımın ve ani yavaşlamada bara geriliminin yükselmesini önler.'),
  P('Doluluk oranı en çok **%96** olmalıdır; nedeni bir sonraki bölümde anlatılan bootstrap kondansatörüdür.'),

  H1('5. Kapı sürme ve bootstrap'),
  P('Alt MOSFET’in kaynağı (şönt üzerinden) GND’dedir; kapısını 12 V ile sürmek kolaydır. Üst MOSFET’in kaynağı ise faz ucudur ve iletimdeyken +40 V’a çıkar; kapısının bundan 10–12 V daha yukarıda olması gerekir.'),
  P('Bu gerilim **bootstrap** devresiyle elde edilir: alt MOSFET iletimdeyken faz ucu GND’ye iner ve 1 µF’lık kondansatör 12 V’tan 4,7 Ω direnç ve ES1D diyot üzerinden dolar. Üst MOSFET açılırken sürücü bu kondansatörü “yüzen” bir kaynak olarak kullanır (üst kol sürüş gerilimi yaklaşık 10,9 V).'),
  P('Kondansatör yalnızca alt MOSFET iletimdeyken dolduğu için iki kural vardır:'),
  B('Kalkıştan önce yazılım üç alt MOSFET’i kısa süre iletime sokarak kondansatörleri doldurur.'),
  B('Çalışırken doluluk oranı %96 ile sınırlanır; böylece her PWM periyodunda kondansatör tazelenir.'),
  P('Sürücünün besleme gerilimi 6,7 V’un altına düşerse sürücü kendi çıkışlarını kapatır (düşük gerilim kilidi). 12 V kaybolursa köprü kendiliğinden kapanır.'),

  H1('6. Akım ölçümü ve aşırı akım koruması'),
  P('Her fazın alt MOSFET’i ile GND arasında 2 mΩ’luk bir şönt vardır; 15 A akımda üzerinde yalnızca 30 mV düşer. Bu küçük gerilim, işlemcinin içindeki bir op-amp ile yükseltilip ADC’ye verilir. Op-amp ayrı bir parça değildir; şemada (sayfa 4, 5, 6) kesik çizgili kutunun içine yalnızca devre okunabilsin diye çizilmiştir. Üç fazda aynı devre vardır.'),
  new Paragraph({
    alignment: AlignmentType.CENTER, spacing: { before: 120, after: 60 },
    children: [new ImageRun({ type: 'png', data: fs.readFileSync(path.join(__dirname, '..', 'uretim', 'resimler', 'akim_olcumu.png')), transformation: { width: 640, height: 276 },
      altText: { title: 'Akım ölçümü', description: 'Faz U akım ölçüm devresi: şönt, Kelvin uçları, kaydırma direnci, işlemcinin içindeki op-amp', name: 'akim' } })],
  }),
  P('Şekil 2 – Faz U akım ölçümü (şema sayfası 4)', { align: AlignmentType.CENTER, size: 19, color: '595959', after: 200 }),
  H2('Devre adım adım'),
  table([2400, 4838, 2400], ['Aşama', 'Ne yapar', 'Sayı'], [
    ['Şönt (R37, R47, R57)', 'İçinden geçen akımı gerilime çevirir.', '2 mΩ: 15 A → 30 mV'],
    ['Kelvin uçları (NT1–NT6)', 'Gerilim, akım taşımayan iki ince yolla şönt pedlerinin iç kenarından alınır; iki yol kartta yan yana gider. Böylece lehim ve bakır direnci ile çevredeki manyetik alan ölçüme karışmaz.', '—'],
    ['Kaydırma direnci (R14, 40,2 kΩ → 3,3 V)', 'Akım sıfırken op-amp girişini 80 mV’a taşır. Bu sayede akım ters yönde akarken giriş eksiye inmez ve çıkış ölçüm aralığının ortasında durur: akım iki yönde ölçülebilir.', '80,1 mV'],
    ['Giriş koruması (R13 + R25, 2 × 499 Ω; ortalarında D18, BAV199)', 'Şönt koparsa işlemci bacağına giden gerilimi sınırlar (aşağıda). Normal çalışmada yalnızca 998 Ω’luk giriş direncidir.', '± 1,25 V (bacak sınırı 4,0 V)'],
    ['Op-amp + R15, R16', 'Şönt gerilimini 20,1 kat yükseltir.', 'çıkış = 1,647 V + 40,2 mV/A × I'],
    ['Süzgeç (C27, C28)', 'Anahtarlama anındaki iğneleri bastırır.', '≈ 350 kHz'],
    ['ADC', 'Op-amp çıkışını sayıya çevirir (PA2, PA6, PB1).', '1 adım = 0,02 A; aralık ± 38,6 A'],
  ]),
  gap(),
  P('**Akımın yönü:** alt MOSFET’ten şönt üzerinden GND’ye akan akım çıkışı 1,65 V’un üstüne çıkarır. Köprüden motora giden akım, alt MOSFET iletimdeyken şöntten ters yönde geçer ve çıkışı 1,65 V’un altına indirir.'),
  P('**Ölçüm anı:** bir fazın akımı şöntten yalnızca o fazın alt MOSFET’i iletimdeyken geçer. Bu yüzden yazılım akımı gelişigüzel değil, PWM’e eşzamanlı olarak, alt MOSFET iletime girdikten en az 6,2 µs sonra örnekler. Üç faz akımının toplamı sıfır olduğu için her an iki ölçüm yeter; üç şönt bulunması, yazılımın her an ölçüm süresi en uzun olan iki fazı seçebilmesini sağlar.'),
  P('**Sıfır noktası:** dirençlerin %1’lik toleransı sıfır noktasını en çok ± 1,6 A, op-amp’ın kendi giriş hatası (± 3 mV) ± 1,5 A kaydırabilir; toplam en çok ± 3,1 A. Yazılım her çalıştırmadan önce, PWM kapalıyken sıfırı ölçer ve düşer; en kötü kartta bile ölçüm aralığı ± 35,5 A kalır.'),
  H2('Şönt koparsa (Rev E’de eklendi)'),
  P('Normalde ölçüm noktasını GND’ye yakın tutan şöntün kendisidir. Şönt açık devre olursa (soğuk lehim, çatlak) bu nokta, alt MOSFET iletime girince yaklaşık 12 V’a, MOSFET de kısa devre ise bara gerilimine çıkar. İşlemcinin bu bacakları en çok 4,0 V’a dayanır ve içlerinde beslemeye doğru koruma diyodu yoktur; önlem alınmasa işlemci de yanardı.'),
  P('Bu yüzden giriş direnci ikiye bölündü (2 × 499 Ω) ve ortasına GND’ye ters paralel bağlı bir çift diyot (BAV199) kondu. Diyotlar orta noktayı ± 1,25 V’ta tutar; işlemci bacağı en çok 1,25 V görür, eksi yönde bacaktan akan akım en çok 1,9 mA’dir (sınır 5 mA). Normal çalışmada giriş gerilimi 0,2 V’un altındadır, diyotlar iletmez; toplam direnç değişmediği için kazanç aynıdır.'),
  B('Diyot **BAV199** (düşük kaçaklı) olmalıdır. İşaret amper başına 2 mV olduğundan sıradan bir diyodun (BAV99, BAT54S) kaçak akımı ölçümü bozar. BAV199 ile hata, veri sayfasının en kötü değeriyle 85 °C’de 0,2 A’in altındadır.'),
  B('Yazılım açılışta sıfır noktasını ölçer; **1,65 V ± 0,2 V dışındaysa çalışmayı reddeder.** Şönt bağlı değilse op-amp çıkışı 3,3 V’a dayanır; böylece kopuk şöntle hiç anahtarlama yapılmaz.'),
  B('Üretimde, enerji vermeden önce her alt MOSFET’in kaynak ucu ile GND arası ölçülür (0,1 Ω’un altında olmalı).'),
  note('**Sınır:** bu koruma işlemciyi korur. Şönt çalışma sırasında koparsa kapı sürücüsü ya da MOSFET yine zarar görebilir.'),
  gap(),
  H2('Aşırı akım koruması'),
  P('Ölçülen akım iki işte kullanılır. Birincisi **akım sınırlama**: yazılım akım belirlenen sınırı aşınca doluluk oranını kısar (kalkışta ve ani yüklenmede). İkincisi **aşırı akım koruması**: op-amp’ın (+) giriş bacağı aynı zamanda işlemcinin içindeki bir karşılaştırıcıya bağlıdır. Akım eşiği geçtiğinde karşılaştırıcı, yazılımı beklemeden zamanlayıcının “fren” girişi üzerinden altı PWM çıkışını kapatır.'),
  P('Karşılaştırıcı yükseltilmiş işareti değil, giriş bacağındaki küçük gerilimi izler: akım sıfırken 80 mV, amper başına 1,95 mV; 35 A için 148 mV. Bu kadar küçük bir gerilimde karşılaştırıcının kendi hatası (– 9 … + 3 mV) ve eşik üretecinin hatası önem kazanır: **kalibre edilmezse eşik ± 7,5 A’e kadar sapabilir.** Bu yüzden yazılım açılışta, motor dururken eşiği tarar ve karşılaştırıcının döndüğü noktayı “sıfır akım” olarak kaydeder; eşik bu noktanın üstüne kurulur (35 A için 85 adım). Kalibre edilmiş eşik 35 ± 1,2 A’dir.'),
  P('Alt MOSFET akımı devraldığı anda şöntün kendi endüktansı (en çok 5 nH) giriş bacağında kısa bir iğne oluşturur (hesapla en çok 0,33 V, 1,9 µs’de söner). Yanlış kesme olmaması için yazılım karşılaştırıcıyı her anahtarlamadan sonra 3 µs körler.'),
  note('**Sınır:** akım yalnızca alt kolda ölçülür. Faz ucunun toprağa (şaseye) kısa devresinde akım şöntten geçmez; bu arıza elektronik olarak algılanmaz, yalnızca besleme hattındaki dış sigorta korur.'),
  gap(),

  H1('7. Sensörsüz konum algılama ve kalkış'),
  H2('7.1 Çalışırken'),
  P('Dönen rotorun mıknatısları sargılarda devirle orantılı bir gerilim (BEMF) üretir. Her adımda bir sargı boştadır ve bu sargının ucundaki gerilim, rotor döndükçe 0 V ile bara gerilimi arasında yükselir ya da düşer. Bu gerilimin bara geriliminin yarısından geçtiği an (“sıfır geçişi”) adımın tam ortasıdır; yazılım bu andan 30 elektriksel derece sonra bir sonraki adıma geçer.'),
  P('Faz gerilimleri 39 kΩ / 2,2 kΩ bölücülerle indirilir (40 V → 2,14 V) ve işlemcinin ADC girişlerine verilir. Her girişte, gerilimi GND ile 3,3 V arasında tutan bir BAT54S kıskaç diyodu vardır. Bara gerilimi ayrı bir bölücüyle (39 kΩ / 2,0 kΩ, 40 V → 1,95 V) ölçülür. İki bölücünün oranı farklıdır; yazılım karşılaştırmadan önce ikisini aynı ölçeğe getirir.'),
  P('Üç bölücünün alt uçları doğrudan GND’ye değil, işlemcinin PB5 bacağına bağlıdır. PB5 “0” çıkışı iken bölücü devrededir (yüksek devir). PB5 giriş yapılırsa bölücü devreden çıkar ve küçük BEMF gerilimleri bölünmeden ölçülür; düşük devirde duyarlılığı artırmak için kullanılır.'),
  H2('7.2 Kalkış'),
  P('Motor dururken BEMF yoktur, dolayısıyla rotorun yeri bilinemez. Kalkış üç aşamada yapılır:'),
  ...numbered([
    '**Hizalama:** iki sargıya düşük doluluk oranıyla kısa süre akım verilir; rotor bilinen bir konuma çekilir.',
    '**Açık çevrim hızlanma:** adımlar, giderek kısalan sabit sürelerle “körlemesine” uygulanır; rotor alanı izleyerek hızlanır.',
    '**Kapalı çevrime geçiş:** BEMF güvenilir biçimde ölçülecek kadar büyüyünce yazılım adım geçişlerini sıfır geçişlerine göre yapmaya başlar.',
  ]),
  note('**Sınır:** sensörsüz yöntem çok düşük devirde çalışmaz; her motor için bir en düşük çalışma devri vardır (çoğu motorda anma devrinin %5–10’u dolayı). Kalkış süreleri ve akımı motora ve yüke göre yazılımda ayarlanır; ağır yük altında kalkış en zor durumdur ve prototipte denenmelidir.'),
  gap(),

  H1('8. Kumanda girişleri ve göstergeler'),
  table([1700, 3200, 4738], ['Giriş / çıkış', 'Nasıl bağlanır', 'Nasıl çalışır'], [
    ['Hız potu (J7)', '10 kΩ pot: üst ucu J7-1 (V+), orta ucu J7-2 (POT), alt ucu J7-3 (GND)', 'Pot üst ucu yaklaşık 2,95 V’tur. Yazılım 0 V’u sıfır hız, 2,7 V ve üstünü tam hız kabul eder. Orta uç 22 kΩ + 100 nF süzgeçten ve kıskaç diyodundan geçerek işlemciye gider.'],
    ['START (J8-2)', 'J8-2 ile GND (J8-1) arasına kuru kontak', 'Kontak **kapalı** = çalış, **açık** = dur. Kablo koparsa motor durur. Kontak akımı 0,6 mA, süzgeç 1 ms.'],
    ['YÖN (J8-3)', 'J8-3 ile GND (J8-4) arasına kuru kontak', 'Kontak açık = bir yön, kapalı = ters yön.'],
    ['SW1 düğmesi', 'Kart üzerinde', 'START kontağıyla aynı girişe bağlıdır (paralel). Giriş seviye olarak okunduğunda düğme yalnızca basılı tutulurken çalıştırır; deneme içindir. Aşağıdaki nota bakın.'],
    ['LED’ler', 'Kart üzerinde', 'Yeşil: 3,3 V var. Mavi (DURUM) ve kırmızı (HATA) yazılım tarafından yakılır.'],
    ['UART (J5)', '3,3 V seviyeli, TX / RX / GND', 'İzleme ve ayar için seri bağlantı.'],
    ['SWD (J6)', 'ST-LINK programlayıcı', 'Yazılım yükleme ve hata ayıklama.'],
  ]),
  gap(),
  P('START ve YÖN girişlerinde klemens ile işlemci arasında seri bir diyot vardır; klemense yanlışlıkla +30 V’a kadar gerilim uygulanırsa diyot keser ve işlemciye akım akmaz. Pot beslemesi GND’ye kısa devre edilirse akım 14 mA ile sınırlanır. Bu girişler **yalıtılmış değildir** ve 24 V’luk PLC çıkışıyla doğrudan sürülemez; PLC’den kumanda için röle kontağı kullanılmalıdır.'),
  note('**START girişinin okunma biçimi (yazılım kararı).** Kart üstü düğme ile J8-2 klemensi aynı işlemci girişini paylaşır; yazılım bu girişi tek bir biçimde okuyabilir:\n'
    + '**Seviye (önerilen):** kontak kapalı olduğu sürece çalışır, açılınca durur. Kablo koparsa motor durur. Düğme yalnızca basılı tutulurken çalıştırır.\n'
    + '**Darbe (bas-çalış / bas-dur):** her basış durumu değiştirir. Bu durumda klemense kalıcı kontak bağlanamaz ve kablo kopması algılanmaz.\n'
    + 'Belgenin geri kalanı seviye okumaya göre yazılmıştır.'),
  gap(),

  H1('9. Korumalar'),
  table([2300, 3238, 2300, 1800], ['Olay', 'Ne olur', 'Eşik', 'Kim yapar'], [
    ['Kartta kısa devre (MOSFET ya da TVS arızası)', 'Besleme hattındaki dış sigorta atar', '20 A, en az 60 V DC — **kartta sigorta yoktur**', 'Kurulumu yapan'],
    ['Ters besleme (+ ve – ters bağlandı)', 'Q7 kapalı kalır, kart enerjilenmez; zarar oluşmaz', '48 V’a kadar ters gerilim', 'Donanım (Q7 + U7)'],
    ['Gerilim darbesi', 'TVS darbeyi sınırlar', '53,3–58,9 V’ta iletim, en çok 77,4 V', 'Donanım'],
    ['Aşırı akım (kısa devre, sıkışma)', 'Altı PWM çıkışı kapanır', '35 A (açılışta kalibre edilir)', 'Donanım (karşılaştırıcı), eşiği yazılım kurar'],
    ['Akım sınırı', 'Doluluk oranı kısılır', 'Motora göre (örn. 20 A)', 'Yazılım'],
    ['Frenlemede bara yükselmesi', 'Fren dirençleri devreye girer, enerji ısıya döner', '50 V (≈ 610 W’a kadar)', 'Donanım (karşılaştırıcı), eşiği yazılım kurar'],
    ['Bara aşırı gerilimi (fren yetmezse)', 'Köprü kapatılır, motor serbest kalır', '52 V', 'Yazılım'],
    ['Düşük besleme', 'Motor durdurulur', '< 22 V', 'Yazılım'],
    ['Besleme çok düşük', '12 V kesilir, sürücüler kapanır', 'bara < 18,1 V, sürücü < 6,7 V', 'Donanım'],
    ['Aşırı sıcaklık (NTC)', 'Önce uyarı, sonra durdurma', '≈ 80 °C uyarı (2,4 V), ≈ 100 °C dur (2,7 V)', 'Yazılım'],
    ['Reset / yazılım çalışmıyor', 'Köprü kapalı kalır', '–', 'Donanım (10 kΩ dirençler)'],
    ['Kalkış başarısız / senkron kaybı', 'Durdurulur, yeniden denenir ya da hata verilir', 'yazılımda belirlenir', 'Yazılım'],
  ]),
  gap(),
  note('**Bu kartta olmayan korumalar:** giriş sigortası (besleme hattına konmalıdır), faz–toprak kısa devre algılama, girişlerde yalıtım, güvenli tork kesme (STO), ilk enerjilenmede dolma akımı sınırlaması.'),
  gap(),

  note('**Güvenlik:** MOSFET’lerin metal sırtı elektriksel olarak canlıdır (üst MOSFET’lerde +40 V, alt MOSFET’lerde faz gerilimi). Ortak soğutucuya yalıtım pedi ve yalıtımlı vida burcu ile bağlanmalıdır. 15 A sürekli akım için soğutucu şarttır (toplam ısıl direnç ≤ 5,2 °C/W).'),
  gap(),

  H1('10. Duruş ve frenleme'),
  P('START kontağı açıldığında ya da bıçak sıkıştığında motorun hızla durması gerekir. Yazılım üç yoldan birini uygular:'),
  B('**Serbest duruş:** altı MOSFET kapatılır; motor yükün sürtünmesiyle kendiliğinden durur. Baraya enerji geri dönmez.'),
  B('**Frenleme (asıl yöntem):** yazılım motora ters yönde moment uygular. Motor jeneratör gibi çalışır ve enerjiyi baraya geri verir; bara 50 V’u geçince fren devresi bu enerjiyi dirençlerde ısıya çevirir.'),
  B('**Kısa devre freni:** üç alt MOSFET iletime sokulur; enerji motor sargısında harcanır. Düşük devirde işe yarar.'),
  H2('Fren devresi (Rev G’de eklendi)'),
  P('Trafolu besleme frenleme enerjisini geri alamaz; dört bara kondansatörü de 40 V’tan 52 V’a yükselirken yalnızca yaklaşık 2,2 J alabilir. Bu yüzden karta bir fren devresi kondu: Q8 iletime girdiğinde R80 ve R81 (paralel 4,1 Ω) baraya bağlanır ve 50 V’ta yaklaşık 12 A çekerek 610 W harcar.'),
  P('Fren devresi kartın sağ ucunda, kendi bölgesindedir (Rev J): işlemcinin ölçüm devrelerinden ve besleme girişinden uzakta, son bara kondansatörünün ötesinde. İki direnç karta yatay takılır; bacakları üreticinin verdiği biçimde bükülüdür, gövde karttan yaklaşık 4 mm yukarıda durur. Dirençler frenlemede ısınır; en yakın elektrolitik kondansatöre uzaklıkları 10 mm’den fazladır.'),
  P('Q8’i işlemcinin içindeki bir karşılaştırıcı (COMP3) yönetir. Karşılaştırıcının bir girişi bara geriliminin ölçüldüğü bacaktır (PA0), öbür girişi yazılımın kurduğu eşiktir, çıkışı PB7 bacağıdır. Eşik bir kez kurulduktan sonra fren donanımda çalışır: bara 50 V’u geçince Q8 açılır, 49,6 V’un altına inince kapanır. U8, işlemcinin 3,3 V’luk çıkışını Q8’in kapısı için 12 V’a çevirir. İşlemci resetteyken R84 freni kapalı tutar.'),
  table([3400, 2300, 3938], ['Büyüklük', 'Değer', 'Açıklama'], [
    ['Tepe fren gücü', '≈ 610 W', 'Motorun tam elektrik gücü 588 W: motor tam gücüyle frenlenebilir'],
    ['Duruş başına enerji', '≈ 56 J', 'İki direncin tek darbede alabildiği; üretici grafiğinden'],
    ['Varsayılan ihtiyaç', '≈ 34 J', 'Dönen kütle 5 kg·cm², 3500 d/dk kabul edildi; motor ölçülünce yeniden hesaplanmalı'],
    ['Ortalama güç', '≤ 8 W', 'Yazılım sınırlar: 56 J’lük duruş en sık 7 saniyede bir'],
  ]),
  gap(),
  note('**Sınırlar:** besleme 48 V’u aşmamalıdır; 49 V’un üstünde fren kendiliğinden devrede kalır ve dirençler saniyeler içinde aşırı ısınır. Yazılım frenin açık kalma süresini izler, sınır aşılırsa freni kapatıp hata verir. Fren yetmezse bara 52 V’a çıkar ve yazılım köprüyü kapatır; motor serbest kalır.'),
  gap(),

  H1('11. Çalışma sırası'),
  ...numbered([
    '**Enerji verilir.** Bara dolar, 12 V ve 3,3 V oluşur, işlemci açılır. Köprü kapalıdır. Yeşil LED yanar.',
    '**Açılış denetimleri.** Yazılım bara gerilimini (22–52 V arası), sıcaklığı ve akım ölçümlerinin sıfır noktalarını ölçer. START kontağı açılışta kapalıysa motor çalıştırılmaz; kontağın önce açılıp sonra kapanması beklenir.',
    '**START verilir.** Bootstrap kondansatörleri doldurulur, rotor hizalanır, açık çevrimle hızlandırılır, BEMF yeterli olunca kapalı çevrime geçilir.',
    '**Çalışma.** Yazılım pot değerini okur, doluluk oranını rampayla hedefe götürür, her adımda sıfır geçişini izler, akımı, bara gerilimini ve sıcaklığı denetler.',
    '**START kaldırılır.** Yazılım seçilen duruş yöntemini uygular (bölüm 10) ve yeni START komutunu bekler.',
    '**Arıza.** Koruma devreye girerse köprü kapatılır, kırmızı LED arızayı gösterir. Arıza nedeni ortadan kalkıp START kontağı açılıp yeniden kapatılana kadar motor çalıştırılmaz.',
  ]),

  H1('12. Yazılımın uyması gereken ayarlar'),
  P('Donanım bu değerlere göre hesaplanmıştır; yazılım bunlara uymazsa kart zarar görebilir.'),
  table([3400, 2300, 3938], ['Ayar', 'Değer', 'Neden'], [
    ['PWM frekansı', '20 kHz', 'MOSFET anahtarlama kaybı ve soğutucu buna göre hesaplandı'],
    ['Ölü zaman', '≥ 500 ns', 'Sürücüde kilit yok; MOSFET kapanması ≈ 300 ns'],
    ['En büyük doluluk oranı', '%96', 'Bootstrap kondansatörünün tazelenmesi'],
    ['Aşırı akım eşiği (karşılaştırıcı)', '35 A = sıfır akım kodu + 85 DAC adımı; açılışta kalibre edilir', 'Kalibrasyonsuz eşik ± 7,5 A’e kadar sapar'],
    ['Karşılaştırıcı körleme süresi', '3 µs (her anahtarlamadan sonra)', 'Şönt endüktansının iğnesi yanlış kesme yaptırmasın'],
    ['Akım örnekleme anı', 'Alt MOSFET iletimdeyken, anahtarlamadan ≥ 6,2 µs sonra', 'Akım şöntten yalnızca o sırada geçer; süzgeçlerin oturma süresi'],
    ['Akım ölçeği', '40,2 mV / A, sıfır 1,647 V, aralık ± 38,6 A', 'Sıfır noktası her çalıştırmada ölçülmeli'],
    ['Açılışta sıfır noktası denetimi', '1,65 V ± 0,2 V dışındaysa çalışma (hata ver)', 'Şönt bağlı değilse çıkış 3,3 V’a dayanır; kopuk şöntle anahtarlama yapılmaz'],
    ['Bara gerilimi ölçeği', '39 kΩ / 2,0 kΩ (3,3 V = 67,6 V)', 'Rev B’de değişti'],
    ['Faz gerilimi ölçeği', '39 kΩ / 2,2 kΩ (PB5 = 0 iken)', 'Bara ölçeğinden farklı; yazılım ölçekler'],
    ['Aşırı gerilim / düşük gerilim', '52 V / 22 V', 'TVS 53,3 V’ta iletime başlar'],
    ['Fren karşılaştırıcısı (COMP3)', '(+) PA0, (–) DAC: 50,0 V → 2,439 V; histerezis 20 mV; çıkış PB7 (AF8)', 'Eşik donanımda karşılaştırılır; DAC yalnız iç bağlantı kipinde kullanılır'],
    ['Fren gözetimi', 'Ortalama fren gücü ≤ 8 W; 0,3 s’den uzun kesintisiz açıksa kapat ve hata ver; bekçi zamanlayıcı açık', 'Besleme yüksekse ya da Q8 arızalıysa dirençler aşırı ısınır'],
    ['Pot tam skala', '2,7 V', 'Pot üst ucu ≈ 2,95 V'],
    ['START / YÖN', '“0” = kontak kapalı (etkin); START seviye olarak okunur', 'Girişler 3,3 V’a çekili; kablo kopunca motor durur'],
    ['Sıcaklık', '2,4 V uyarı, 2,7 V dur', 'NTC 80 °C / 100 °C'],
    ['PB4 (UART RX)', 'Açılışta UCPD1_DBDIS biti kurulmalı, iç yukarı çekme açılmalı', 'PA10 yüksekken işlemcinin içindeki 5,1 kΩ direnç PB4’ü GND’ye çeker'],
    ['PC13 (U fazı alt PWM)', 'Çıkış hızı “düşük” seçilmeli', 'Bu bacak en çok 3 mA verebilir; devrede 0,36 mA çekiliyor'],
  ]),
  gap(),

  H1('13. Çalışma mantığı ile kartın karşılaştırılması'),
  P('Bu belgede anlatılan her işlev, kartın gerçek bağlantı listesinde ve parça veri sayfalarında tek tek izlendi. Denetim kalıcı olarak tasarım araçlarına eklendi; tasarım her değiştiğinde yeniden çalışır ve sonucu **uretim/denetim_raporu.txt** dosyasının 4. ve 5. bölümlerine yazar.'),
  table([4300, 3838, 1500], ['Denetlenen', 'Kapsam', 'Sonuç'], [
    ['Entegre bacak numaraları ↔ üretici veri sayfaları', 'LM5017, LDL1117, LM5109B, LM5050-1, MOSFET’ler (TO-220 ve TOLL), BAT54S, diyotlar, LED; işlemcinin kullanılan 33 bacağı', 'Uyumlu'],
    ['İşlemci bacaklarının işlevi', 'PWM çıkışları TIM1 kanallarında, akım girişleri op-amp ve karşılaştırıcı bacaklarında, ölçümler ADC bacaklarında', 'Uyumlu'],
    ['Güç yolu ve beslemeler', 'J1 → ideal diyot → bara; TVS ve kondansatör yönleri; 12 V ve 3,3 V zinciri', 'Uyumlu'],
    ['Ters besleme koruması', 'Q7’nin yönü, U7’nin altı bacağı, D15–D17 yönleri; Q7’nin giriş tarafında ters gerilimde iletecek parça bulunmadığı', 'Uyumlu'],
    ['Her faz için 5 işlev zinciri (3 faz)', 'PWM → sürücü, sürücü → MOSFET → şönt, bootstrap, akım ölçümü ve yönü, BEMF bölücü ve kıskaç', 'Uyumlu'],
    ['Ölçümler ve kumanda girişleri', 'Bara gerilimi, NTC, pot, START, YÖN, düğme, LED’ler, UART, SWD', 'Uyumlu'],
    ['Kart (PCB) ↔ şema', '192 parça, 524 ped: her pedin bağlantısı, kılıf ve değer', 'Uyumlu'],
    ['Kart üzerindeki yazılar ↔ pedler', 'İki yüzdeki 45 klemens / konnektör yazısı (+40V, GND, U, V, W, POT, START, YÖN …)', 'Uyumlu'],
    ['Denetimin kendisi', 'Kasıtlı 33 bağlantı hatası (ters diyot, çapraz PWM, ters kutup, ters takılmış Q7, yer değiştirmiş uçlar …) verildi', '33 / 33 yakalandı'],
  ]),
  gap(),
  P('**Sonuç:** çalışma mantığı ile kartın yapılışı arasında uyumsuzluk bulunmadı. Rev C’de ters besleme koruması eklendikten sonra bütün denetimler yeni devreyle yeniden çalıştırıldı. Rev D’de akım ölçümü baştan denetlendi: devre ve hesaplar doğru bulundu; kartta ölçüm hatlarının şönt pedlerinden çıkış yeri ve güzergâhı düzeltildi, yazılımın yapması gereken kalibrasyon ve körleme belirlendi (bölüm 6). Rev E’de şöntün kopması durumuna karşı işlemci girişlerine koruma, her faza da boş snubber yeri eklendi. Rev F’de giriş sigortası daha ucuz olan 6,3 × 32 mm seramik tüp sigortaya çevrildi. Rev G’de fren devresi eklendi. Rev H’de kart üstündeki sigorta kaldırıldı (dış sigorta şarttır) ve yerleşim gözden geçirilip sıkışık yerler açıldı. Rev J’de fren devresi işlemcinin yanından alınıp kartın sağ ucundaki kendi bölgesine taşındı, fren dirençleri yatay montaja çevrildi ve kart 162 mm’den 180 mm’ye uzadı; devre şeması değişmedi. Kart yeniden yönlendirildi ve bütün denetimler yeniden çalıştırıldı. Karşılaştırma sırasında yazılımın dikkat etmesi gereken üç nokta belirlendi: iki işlemci özelliği (PB4 ve PC13, bölüm 12) ve START girişinin düğmeyle ortak olması (bölüm 8).'),
  P('Bu denetim bağlantıların ve değerlerin doğruluğunu gösterir; kartın gerçekte çalıştığını göstermez. Isınma, gürültü, kalkış davranışı, ters bağlantı koruması ve elektromanyetik uyumluluk ancak prototip üzerinde ölçülerek doğrulanabilir.'),

  H1('14. Bağlantı klemensleri', true),
  table([1300, 2700, 5638], ['Klemens', 'Uçlar', 'Açıklama'], [
    ['J1', '+40V, GND', 'Besleme girişi, 22–48 V DC. Ters bağlanırsa kart çalışmaz ama zarar görmez; bağlantıyı düzeltmek yeterlidir.'],
    ['J2, J3, J4', 'U, V, W', 'Motor fazları. Motor ters dönüyorsa herhangi iki faz yer değiştirilir ya da YÖN kontağı kullanılır.'],
    ['J7', 'V+, POT, GND', 'Hız potu, 10 kΩ'],
    ['J8', 'GND, START, YÖN, GND', 'Kuru kontak girişleri'],
    ['J5', '3V3, TX, RX, GND', 'UART, 3,3 V seviyeli. 3V3 ucundan en çok 2 mA alınabilir.'],
    ['J6', '3V3, CLK, GND, DIO, RST', 'SWD programlama'],
    ['Sigorta', '–', '**Kartta yoktur.** Besleme hattına 20 A, en az 60 V DC anmalı bir sigorta konmalıdır (trafolu beslemede trafo ile doğrultucu arasına ya da trafonun primerine).'],
  ]),
];

const numbering = { config: [
  { reference: 'madde', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
  ...[1, 2, 3].map(n => ({ reference: 'sira' + n, levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 360 } } } }] })),
] };

const doc = new Document({
  creator: 'BLDC sürücü projesi', title: 'BLDC Motor Sürücü Kartı - Çalışma Mantığı (Rev J)',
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
      new TextRun({ text: 'BLDC motor sürücü kartı – Çalışma mantığı – Rev J        sayfa ', font: FONT, size: 16, color: '7F7F7F' }),
      new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: '7F7F7F' })] })] }) },
    children: body,
  }],
});

Packer.toBuffer(doc).then(buf => {
  const out = path.join(__dirname, 'calisma_mantigi.docx');
  fs.writeFileSync(out, buf);
  console.log('wrote', out, buf.length, 'bytes');
});
