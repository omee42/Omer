# 500 W Sensörsüz BLDC Motor Sürücü — Rev K (tek entegreli)

40 V DC ile beslenen, 500 W sınıfı 3 fazlı fırçasız motoru sensörsüz süren kartın **tek entegreli** sürümü.
Rev J'deki işlemci, üç kapı sürücü, üç akım yükselteci, 12 V dönüştürücü ve 3,3 V regülatörün yerini tek bir entegre
alır: **TI MCF8329HS** (yazılım gerektirmeyen sensörsüz FOC denetleyici + 3 fazlı kapı sürücü + akım yükselteci).

![Kartın dizilmiş hali (3B çizim)](dokuman/3b_gorunum/3b_genel.png)

> **Durum: tasarım tamam, kart henüz üretilip denenmedi.** Şema, kart ve bütün hesaplar otomatik denetimlerden
> hatasız geçiyor; ama bu entegreyle ilk kart olduğu için satıştan önce **prototipte gerçek motorla (kırkma makinesinin
> yükünde kalkış ve fren) doğrulanmalıdır.** Rev J (işlemcili sürüm, üst klasörde) yedek olarak duruyor.

| | Rev J | **Rev K** |
|---|---|---|
| Kart | 180 × 67,5 mm | **127 × 64 mm** (alan %33 küçük) |
| Takılan parça | 186 (77 kalem) | **101 (52 kalem)** |
| Denetim | işlemci + yazılım | **MCF8329HS, yazılım yok** (ayarlar I2C ile bir kez yüklenir) |
| MOSFET | 6 × TO-220 benzeri, dik | **6 × 5×6 mm SMD (CSD19532Q5B, 100 V, 4,9 mΩ)** |
| Akım ölçümü | 3 şönt + 3 yükselteç | **tek şönt (2 mΩ), yükselteç entegrenin içinde** |
| Dış bakır | 2 oz | **1 oz (35 µm)** — akım yolları iki katmanda paralel |
| Fren devresi | kartta takılı | **yalnız yeri var (19 parça takılmaz)**; entegre aktif frenleme yapar |

## İçindekiler

- [Yerleşim kuralları: kaynaklar ve bu kartta nasıl uygulandı](#yerleşim-kuralları-kaynaklar-ve-bu-kartta-nasıl-uygulandı)
- [Kartın bölgeleri](#kartın-bölgeleri)
- [Devre](#devre)
- [Soğutma](#soğutma)
- [Entegrenin ayarları](#entegrenin-ayarları)
- [Üretim ve dizgi notları](#üretim-ve-dizgi-notları)
- [Denetim sonuçları](#denetim-sonuçları)
- [Bilinen sınırlar ve açık konular](#bilinen-sınırlar-ve-açık-konular)
- [Dosyalar ve yeniden üretim](#dosyalar-ve-yeniden-üretim)

## Yerleşim kuralları: kaynaklar ve bu kartta nasıl uygulandı

Şema ve kart çizilmeden önce, üreticilerin motor sürücü kartları için yazdığı yerleşim kılavuzları ve TI'ın bu
entegre için yaptığı deneme kartı incelendi. Okunan belgeler:

| Kısaltma | Belge |
|---|---|
| DS | TI MCF8329HS veri sayfası (SLLSG20A), bölüm 10.5 "Layout" ve bacak tablosu — <https://www.ti.com/lit/ds/symlink/mcf8329hs.pdf> |
| EVM | TI MCF8329 deneme kartının şeması ve kart çizimi (kullanım kılavuzu) — <https://www.ti.com/lit/pdf/slvudk0> |
| 959 | TI SLVA959 "Best Practices for Board Layout of Motor Drivers" — <https://www.ti.com/lit/pdf/slva959> |
| F66 | TI SLVAF66 "System Design Considerations for High-Power Motor Driver Applications" — <https://www.ti.com/lit/pdf/slvaf66> |
| A115 | TI SDAA115, düşük dirençli şöntlerde Kelvin bağlantı — <https://www.ti.com/lit/pdf/sdaa115> |
| TV | TI SLMA002 ve SNVA183, açık pedli kılıflarda ısı delikleri — <https://www.ti.com/lit/pdf/slma002>, <https://www.ti.com/lit/pdf/snva183> |
| F68 | TI TIDUF68, 48 V / 16 A evirici başvuru tasarımı — <https://www.ti.com/lit/pdf/tiduf68> |
| FET | TI CSD19532Q5B veri sayfası (SLPS414), ayak izi — <https://www.ti.com/lit/ds/symlink/csd19532q5b.pdf> |

ROHM (şönt yerleşimi), Infineon (PQFN kılıflar) ve kondansatör üreticilerinin (ömür için "10 derece kuralı")
notlarına yalnız arama özetlerinden bakılabildi; aşağıdaki kurallar yukarıdaki TI belgelerine dayanır.

Bu belgelerin ortak önerileri ve kartta karşılıkları (son sütundaki her satır kart üretilirken **otomatik ölçülür**;
sonuçlar `uretim/denetim_raporu.txt`, bölüm 5):

| # | Kural (kaynak) | Bu kartta | Ölçülen |
|---|---|---|---|
| 1 | **Büyük kondansatörler besleme girişinde**, bara ile toprak arasında çok delikli geniş bakırla (959 §3.1, F66) | J1 → ideal diyot → 4 × 1000 µF aynı köşede; artı uçları Q7'nin çıkış bakırında, eksi uçları toprak düzleminde | — |
| 2 | **Yüksek akım döngüsü en kısa, katman değiştirmeden** (959 §3, F66 §4) | bara → üst MOSFET → motor ucu → alt MOSFET → alt bara → şönt → toprak sırası üst yüzde, tek doğrultuda; her faz 16,5 mm genişliğinde bir sütun | faz şeridi 7,2 mm |
| 3 | **Her yarım köprünün yanında seramik kondansatör** (959 §3.1, F68) | her fazda 2 × 2,2 µF + 100 nF (100 V), üst MOSFET'in akaç bakırının hemen üstünde | en uzağı 10,1 mm |
| 4 | **Sürücü MOSFET'lere yakın, kapı döngüsü küçük; kapı hattı ≥ 0,4 mm; kapı direnci kapıda; kaynak dönüşü kapı hattıyla birlikte** (959 §3.2, DS §10.5) | entegre köprünün hemen altında, 180° döndürülmüş: kapı bacakları MOSFET'lere bakar. Her fazın üç hattı (GH, SH, GL) iç katman 2'de 0,4 mm genişlikte, yan yana | direnç–kapı 2,4 mm; GH hattının %94–100'ü SH ile yan yana |
| 5 | **Anahtarlama düğümüne Kelvin bağlantı** (DS §10.5) | SH hattı faz bakırından değil, üst MOSFET'in kaynak pedinden ayrı bir uçla (NT1–NT3) alınır | — |
| 6 | **Şönt, alt MOSFET kaynakları ile yıldız toprak arasında; ölçüm hatları pedin iç kenarından, çift olarak; süzgeç entegrede** (A115, 959 §5) | tek şönt alt baranın ucunda; iki hat pedlerin iç kenarından çıkar, 10 mm boyunca yan yana, deliksiz, üst yüzde | aradaki alan 9 mm²; anahtarlanan bakıra 5,3 mm |
| 7 | **Besleme kondansatörleri entegreyle aynı yüzde, bacağın dibinde, arada delik yok; küçük olan en yakında** (DS §10.5, 959 §5.3) | PVDD 100 nF, AVDD, DVDD, VREG, GVDD, yük pompası ve üç bootstrap kondansatörü: hepsi bacağıyla aynı hizada, üst yüzde, deliksiz | bacak–ped 2,0–8,7 mm (PVDD 2,0; AVDD 2,7; DVDD 2,8; VREG 2,4) |
| 8 | **Kesintisiz toprak düzlemi; açık ped ısı delikleriyle düzleme** (959 §2, TV) | iç katman 1 baştan sona toprak; entegrenin açık pedinde 8 delik (0,3 mm), düzleme doğrudan bağlı | — |
| 9 | **Elektrolitik kondansatörler ısıdan uzak** (kondansatör ömrü: her 10 °C'de yarıya iner) | köprü MOSFET'lerine, Q9'a, R91'e ve şönte uzak | en yakını 13,5 mm |
| 10 | **Duyarlı hatlar anahtarlanan bakırın yanından geçmez** (959 §5) | kumanda girişleri ve klemensleri kartın sol alt köşesinde; köprüyle aralarında kondansatörler ve toprak var | — |
| 11 | **MOSFET ısısı delik tarlasından alt bakıra** (TV, FET) | her MOSFET'in akaç bakırında 20–24 delik; alt yüzde soğutucu çubuğunun bastığı bölge | bkz. [Soğutma](#soğutma) |

Bir kural bilerek gevşetildi: ilk bara kondansatörü (C1) ideal diyot MOSFET'inin (Q7, en çok 0,9 W) yanında durur.
Kural 1 kondansatörü girişe ister; C1'in artı ucu zaten Q7'nin bakırına lehimlidir, yani ısıyı bakır taşır, aradaki
aralık (2 mm) değil.

U fazında üst kapı hattı ile kaynak dönüş hattının arasından alt kapı hattı geçer (aralık 1,55 mm; V ve W'de
0,65 mm). Nedeni entegrenin bacak sırası ve U sütununun entegrenin solunda kalmasıdır; hatlar çaprazlanmadan başka
türlü dizilemiyor.

## Kartın bölgeleri

![Üst bakır ve serigrafi](uretim/resimler/1_ust_bakir_serigrafi.png)

Soldan sağa: **besleme girişi** (J1, ideal diyot, 4 bara kondansatörü) → **üç faz sütunu** (üstte motor klemensi,
altında seramikler, üst MOSFET, alt MOSFET, alt bara) → **fren yeri** (boş). Köprünün altında **entegre**, sol altta
**kumanda** (pot, START / YÖN, I2C, termik anahtar).

| Katman | Kullanım |
|---|---|
| Üst | bütün parçalar, güç bakırı, entegrenin bütün kısa bağlantıları |
| İç 1 | kesintisiz toprak düzlemi |
| İç 2 | kapı hatları (faz başına üç hat), faz şeritlerinin ikinci katı, sinyaller |
| Alt | bara (+40 V) dolgusu, alt baranın ikinci katı, MOSFET'lerin ısı adaları; **parça yok** |

Entegrenin 0,4 mm aralıklı 36 bacağından çıkan her yol elle tanımlıdır (`tools/gen_pcb.py`, `ESC` tablosu): komşu
hatlar arasında en az 0,2 mm kalacak biçimde dirsekler kaydırılmış, besleme bacaklarında delik kullanılmamıştır.
Yalnız kalan yavaş sinyalleri (hız, yön, hata, I2C …) otomatik yol çizici bağlar.

## Devre

Şema: `uretim/sema.pdf` (6 sayfa: genel bakış, güç girişi, denetleyici, köprü, kumanda, fren yeri).

- **Giriş:** J1 → ideal diyot (LM5050-1 + IPT015N10N5; ters bağlantıda kart enerjilenmez) → bara. Bara TVS'i
  SMCJ48A, 4 × 1000 µF / 63 V. **Kartta sigorta yoktur: besleme hattına 20 A, en az 60 V DC sigorta konmalıdır.**
- **Entegrenin beslemesi:** PVDD bacağı 2,2 Ω + 10 µF + 100 nF + TVS (SMAJ48A) üzerinden. Sayısal bölümün akımı dış
  bir MOSFET'ten (Q9 + R91) alınır; yoksa entegre 48 V'ta 1,8 W harcayıp 128 °C'ye çıkardı, böyle 0,93 W / 95 °C.
- **Köprü:** 6 × CSD19532Q5B (aynı ayak izine Infineon BSC040N10NS5 de oturur), 10 Ω kapı dirençleri, 100 kΩ
  kapı–kaynak dirençleri, faz başına boş snubber yeri.
- **Akım ölçümü:** alt bara ile toprak arasında tek 2 mΩ şönt; entegrenin yükselteci (kazanç 20) ±37,5 A ölçer.
- **Kumanda:** J7 10 kΩ pot (0–3 V = dur … en yüksek devir), J8 START ve YÖN kontakları (V+ ucuna kapanır),
  J9 soğutucu termik anahtarı (açılınca sürücü kapanır; anahtar takılmayacaksa R99 yerinde kalır). Her giriş
  seri direnç + kıskaç diyoduyla korunur: uca yanlışlıkla +30 V gelse de entegre bacağı 4,3 V'u geçmez.
- **Göstergeler:** yeşil LED (3,3 V var), kırmızı LED (hata), test noktaları (VBUS, GND, 3V3, GVDD, FG, NFAULT,
  HIZ, FREN).
- **Fren yeri:** entegre motoru baraya enerji basmadan frenler (aktif frenleme). Gerçek makinede duruş yeterince
  hızlı olmazsa kartın sağ ucundaki 19 parçalık bağımsız fren devresi takılır (bara 50 V'u geçince 2 × 8,2 Ω
  direnç devreye girer; entegreden hiçbir şey istemez).

Entegre kartta 180° döndürülmüş durduğu için **motor ucu U = entegrenin C fazı, V = B, W = A**'dır. Dönüş yönü
YÖN kontağıyla seçilir.

## Soğutma

Altı MOSFET'in toplam ısısı 15 A faz akımında ≈ 7,6 W (MOSFET başına 1,26 W). Isı, her MOSFET'in akaç bakırındaki
delik tarlasından alt yüze iner. **Alt yüzde, serigrafiyle işaretli bölgeye (x 47–100 mm, y 19,5–39 mm) bir
alüminyum soğutucu çubuğu, ısı ileten yalıtkan pedle bastırılır**; iki ucundaki H2 ve H3 deliklerinden vidalanır.

- Gereken soğutucu: **en çok 4,9 °C/W** (ortam 60 °C, jonksiyon 110 °C için).
- **Bu bölgede alt bakır gerilim altındadır** (bara ve faz adaları): çubuk yalıtkan ped olmadan takılamaz.
- Soğutucusuz çalıştırılmaz. Kartın bir kutu duvarına bastırılması da aynı işi görür.

## Entegrenin ayarları

Entegre yazılım istemez ama motoruna göre **bir kez ayarlanmalıdır**; ayarlar J5 (I2C, 3,3 V) üzerinden yüklenir
ve entegrenin kalıcı belleğinde saklanır. Yükleme TI'ın bilgisayar programıyla (Motor Studio) ve bir USB–I2C
çeviriciyle yapılır. Bu kartın devresine göre seçilmesi gerekenler:

| Ayar | Değer | Neden |
|---|---|---|
| Akım yükselteci kazancı | 20 V/V | 2 mΩ şöntle ±37,5 A tam ölçek |
| En yüksek motor gerilimi (aşırı gerilimde durma) | 54 V | TVS'ler 53,3 V'a kadar akım çekmez; bacak sınırı 65 V |
| Hız komutu | analog giriş (pot), 0–3 V | J7 |
| START girişi | SPEED/WAKE bacağı: yüksek = çalış | J8; bekleme kipinde 3,3 V ayakta kalır, pot beslenir |
| Duruş | aktif frenleme | kırkma makinesi hızlı durmalı; bara yükselmeden frenler |
| PWM frekansı | 20 kHz | hesaplar bu değerle yapıldı |
| Akım sınırı, kilitlenme koruması, kalkış | motora göre | motorun etiket değerleri ve programın motor ölçümü gerekir |

Ayar adları programda farklı yazılabilir; değerler prototipte doğrulanmalıdır. Ayar yüklenmemiş kart motoru
doğru sürmez.

## Üretim ve dizgi notları

- **4 katman, 1,6 mm; dış bakır 1 oz (35 µm), iç bakır en az 0,5 oz.** En dar yol 0,15 mm (yalnız entegrenin
  bacak çıkışlarında), en dar aralık 0,2 mm; delikler 0,3 / 0,6 mm ve 0,4 / 0,8 mm. Standart 4 katlı üretim sınırları
  içindedir. 2 oz dış bakır **seçilmemelidir**: 0,4 mm aralıklı bacaklar ve 0,15 mm yollar ona uygun değildir.
- Geçiş delikleri maskeyle kapalı olmalıdır (soğutucu bölgesi için de gerekli).
- Entegre (WQFN-36, 0,4 mm) ve MOSFET'ler bacaksız kılıftır: **lehim pastası şablonu ve fırın (reflow) şarttır**,
  havyayla dizilemez. Kaplama olarak ENIG önerilir (ince aralıklı pedlerde düz yüzey).
- Akım yolları 1 oz bakır için iki katmanda paraleldir: faz şeritleri üst + iç katman 2 (15 A'de ısınma 14 °C),
  alt bara üst + alt yüz (9 °C). Hesap IPC-2221 formülüyledir.
- Takılmayan yerler (fren devresi, snubber'lar, C38) malzeme listesinin sonunda adet 0 ile yazılıdır.
- Test noktaları parça değildir (bakır ped).

## Denetim sonuçları

`tools/build.sh` her çalıştığında şu denetimler koşar; biri başarısız olursa çıktı üretilmez.

| Denetim | Sonuç |
|---|---|
| Şema, tasarım tablosu ve KiCad'in çıkardığı bağlantı listesi aynı mı | 136 parça, 69 ağ: aynı |
| Elektriksel hesaplar, bağlantı mantığı ve kart denetimleri (`check_design.py`, `check_pcb.py`) | 98 madde: **0 hata, 0 uyarı** |
| Denetleyicinin kendi sınaması (`test_check.py`): tasarıma tek tek 52 bağlantı hatası konur | **52 / 52 yakalandı** |
| Kart – şema karşılaştırması (her pedin ağı, kılıf, değer) | 136 parça, 350 ped: aynı |
| KiCad tasarım kuralı denetimi (DRC) | **0 ihlal, 0 bağlanmamış uç** |
| Yerleşim kuralları (yukarıdaki tablo), akım yolları, baskı yazıları | hepsi geçti |

Öne çıkan hesap sonuçları (ayrıntı: `uretim/denetim_raporu.txt`): entegre 0,93 W → 95 °C; Q9 0,64 W → 92 °C;
anahtarlama süresi ≈ 24 ns; bara kondansatörlerinin dalgalanma akımı 9,0 A (sınır 9,6 A); ters beslemede en çok
96 V (parçalar 100 V).

## Bilinen sınırlar ve açık konular

- **Kart üretilip denenmedi.** Sensörsüz kalkışın yük altında (kırkma bıçağı sıkışıkken) güvenilirliği ve aktif
  frenlemenin duruş süresi ancak gerçek motorla görülür. Önce TI'ın deneme kartıyla ya da bu kartın birkaç
  prototipiyle denenmesi önerilir.
- Motorun etiket değerleri (akım, devir, kutup sayısı) bilinmiyor; hesaplar 15 A faz akımı, 30 A tepe için yapıldı.
- Bara kondansatörlerinin dalgalanma akımı sınıra yakındır (9,0 / 9,6 A): ortam 60 °C'yi geçecekse beşinci bir
  kondansatör ya da daha yüksek akımlı seri düşünülmelidir.
- Bara 65 V'u aşacak kadar uzun bir darbe entegrenin besleme bacağını da aşar. Asıl koruma entegrenin 54 V'ta
  köprüyü kapatması ve 4000 µF'ın barayı yavaş yükseltmesidir; fren devresi takılırsa bara 50 V'ta tutulur.
- Fiyatlar ve tedarik bu belgenin konusu değildir; bkz. üst klasörde `dokuman/maliyet_analizi.docx`.

## Dosyalar ve yeniden üretim

| Yol | İçerik |
|---|---|
| `kicad/` | KiCad 7 projesi (`bldc_surucu_revk`), proje kitaplıkları (entegrenin simgesi, WQFN-36 ve 5×6 mm ayak izleri) |
| `uretim/` | şema PDF'i, katman çizimleri, Gerber + delik dosyaları (zip), dizgi konumları, malzeme listesi, denetim raporu |
| `dokuman/3b_gorunum/` | 3 boyutlu görüntüler ve tarayıcıda döndürülebilen `kart_3b.html` |
| `tools/` | tasarımın kaynağı: `design.py` (parçalar, bağlantılar, konumlar) ve onu şemaya / karta çeviren betikler |

Her şey `tools/design.py` dosyasından üretilir:

```
tools/build.sh                         # şema -> yerleşim -> yol çizimi -> bitirme + DRC -> çıktılar (birkaç dakika)
tools/test_check.py                    # denetleyicinin sınaması
tools/gorunum3b/uret.sh <model klasörü>  # 3B görünümler (KiCad 3B model kitaplığı gerekir)
```

Gerekenler: KiCad 7 (kicad-cli ve pcbnew Python modülü), numpy, poppler-utils, zip.
