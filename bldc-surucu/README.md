# 500 W Sensörsüz BLDC Motor Sürücü Kartı — 40 VDC, 3 Faz (Rev J)

40 VDC ile beslenen, 500 W sınıfı 3 fazlı fırçasız DC motoru **sensörsüz** (Hall'süz) süren,
hızı **potansiyometre** ile ayarlanan sürücü kartının KiCad şeması, 4 katlı PCB'si ve üretim dosyaları.

![Kartın dizilmiş hali (3B çizim)](dokuman/3b_gorunum/3b_genel.png)

Üstteki görüntü kartın dizilmiş halinin 3 boyutlu çizimidir; başka açılar ve fareyle / parmakla döndürülebilen
görüntüleyici için bkz. [3 boyutlu görünüm](#3-boyutlu-görünüm). Bakır ve serigrafi çizimi:
`uretim/resimler/1_ust_bakir_serigrafi.png`.

> **Rev K (tek entegreli sürüm) ayrı klasördedir: [revK/](revK/README.md).** İşlemci, kapı sürücüler, akım
> yükselteçleri ve iç beslemeler tek entegreyle (TI MCF8329HS) değiştirildi; kart 127 × 64 mm, 101 parça. Henüz
> üretilip denenmedi; bu klasördeki Rev J denenmiş mimarinin son sürümü olarak duruyor.
>
> **Durum:** Rev J — **yerleşim bölgelere ayrıldı:** fren devresi işlemcinin yanından alınıp kartın sağ ucundaki kendi
> bölgesine taşındı, fren dirençleri yatay montaja çevrildi, kart 162 mm'den 180 mm'ye uzadı; devre şeması aynı
> (bkz. [Rev J](#rev-j-bölgelere-ayrılmış-yerleşim)).
> Rev H — **kart üstündeki sigorta kaldırıldı** (besleme hattına dış sigorta şarttır) ve yerleşim baştan
> gözden geçirildi: sıkışık yerler açıldı, montaj deliği köşeye alındı (bkz. [Rev H](#rev-h-sigortasız-giriş-ve-yerleşim-incelemesi)).
> Rev G — motorun hızlı durdurulabilmesi için **fren devresi** eklendi: bara 50 V'u geçince enerji kart
> üstündeki iki dirençte harcanır (bkz. [Rev G](#rev-g-fren-devresi)).
> Rev F — giriş sigortası pahalı bıçak tipinden (yuvasıyla ≈ 9–14 USD) **6,3 × 32 mm seramik tüp sigortaya**
> (klipsleriyle ≈ 2,5–6 USD) çevrildi; kart yeniden yönlendirildi (bkz. [Rev F](#rev-f-ucuz-sigorta)).
> Rev E — şönt koparsa işlemcinin yanmaması için **akım ölçüm girişine koruma** (3 diyot + 3 direnç,
> kart başına ≈ 0,15–0,30 USD, tahmin) ve her faza **boş snubber yeri** eklendi (bkz. [Rev E](#rev-e-giriş-koruması-ve-snubber-yeri)).
> Rev D — akım ölçümü baştan denetlendi: devre ve hesaplar doğru, **kartta ölçüm (Kelvin) hatlarının
> çıkışı ve güzergâhı düzeltildi**, şemaya op-amp çizimi ve hesabı eklendi (bkz.
> [Akım ölçümü](#akım-ölçümü-nasıl-çalışır-neye-güvenilir) ve [Rev D](#rev-d-akım-ölçüm-hatları)).
> Rev C: Rev B'ye **ters besleme koruması (ideal diyot)** eklendi (bkz.
> [Rev C](#rev-c-ters-besleme-koruması)). Rev B: satılacak ürün gözüyle denetlenip düzeltilmiş tasarım (bkz.
> [Rev B denetimi](#rev-b-ürünleştirme-denetimi)). Şema–PCB bağlantı listesi, tasarım kuralları (DRC) ve
> parça zorlanmaları yazılımla doğrulandı (`uretim/denetim_raporu.txt`); kart henüz **üretilip denenmedi**
> ve **yazılımı (firmware) bu teslimatta yok** — satıştan önce yapılacaklar için bkz.
> [Satıştan önce](#satıştan-önce-yapılması-gerekenler).

## Teknik özellikler

| | |
|---|---|
| Besleme | 40 VDC nominal; çalışma 20–48 V (**boşta trafo gerilimi 48 V'u geçmemeli**), karta doğrultulmuş/filtrelenmiş DC girer |
| Motor | 3 faz BLDC/PMSM, sensörsüz (yalnızca 3 faz ucu) |
| Güç | 500 W sürekli; faz akımı 15 A sürekli, 30 A tepe (soğutuculu) |
| Güç katı | 6 × IPP045N10N3 G (100 V, 4,5 mΩ, TO-220), 3 × LM5109B yarım köprü sürücü |
| Kontrolcü | STM32G431RBT6 (dahili 3 op-amp + karşılaştırıcı), pin dizilimi ST **B-G431B-ESC1** ile aynı |
| Akım ölçümü | Her fazın alt kolunda 2 mΩ / 5 W şönt, Kelvin bağlantı, kazanç 20,1 → 40,2 mV/A, ölçüm aralığı ±38,6 A |
| Konum algılama | BEMF bölücüleri (39k / 2k2) + 3 şönt → sensörsüz FOC veya 6 adım |
| Kumanda girişleri | Kuru kontak / NPN (GND'ye çekince aktif); klemensler **GND'ye kısa devreye ve yanlışlıkla verilen +30 V'a dayanır** |
| Hız ayarı | 10 kΩ pot (J7) → ADC; ayrıca START ve YÖN girişleri (J8), kart üstü START/STOP butonu |
| Korumalar | **ters besleme koruması** (ideal diyot: IPT015N10N5 + LM5050-1), **kartta sigorta yok — besleme hattına 20 A dış sigorta şart**, SMCJ48A TVS, donanımsal aşırı akım (karşılaştırıcı → PWM kesme), **fren devresi** (bara 50 V'u geçince, 610 W'a kadar), bara gerilimi ve NTC sıcaklık ölçümü, UVLO ≈ 20 V |
| İç beslemeler | 40 V → 12 V (LM5017 senkron buck, ~200 kHz) → 3,3 V (LDL1117) |
| DC bara | 4 × 1000 µF / 63 V + her yarım köprüde 2,2 µF + 100 nF / 100 V seramik |
| PCB | 180 × 67,5 mm, 4 kat, tüm parçalar üst yüzde, 4 × M3 montaj deliği |
| Arayüz | SWD (J6), UART 3,3 V (J5), 3 durum LED'i |

## Şema nasıl okunur

Şema 7 sayfadır (`uretim/sema.pdf`; KiCad'de `kicad/bldc_surucu_500w.kicad_pro`):

| Sayfa | İçerik |
|---|---|
| 1 · Genel bakış | Blok şema: hangi sayfa ne yapar, aralarında hangi sinyaller gider |
| 2 · Güç | 40 V giriş (sigorta kartın dışında), TVS, bara kondansatörleri, 12 V düşürücü, 3,3 V regülatör |
| 3 · İşlemci | STM32G431, besleme süzme, kristal, reset, SWD / UART bağlantıları, LED'ler |
| 4, 5, 6 · Faz U, V, W | Kapı sürücü, iki MOSFET (yarım köprü), şönt + akım ölçümü, BEMF bölücü, motor klemensi. Üç sayfa aynı devredir |
| 7 · Kumanda | Hız potu, START / YÖN girişleri, buton, NTC sıcaklık ölçümü |

- Sayfaların içinde parçalar **gerçek tellerle** bağlıdır; her bölümün yanında ne işe yaradığı yazar.
- Bir sayfadan başka sayfaya geçen sinyaller bayrak biçimli etiketle biter (ör. `PWM_UH`); aynı adlı
  etiketler birbirine bağlıdır. Etiketin yanındaki `(s. 4)` yazısı sinyalin devam ettiği sayfa numarasıdır.
- Besleme simgeleri (`VBUS`, `+12V`, `+3V3`, `+3.3VA`, `GND`) bütün sayfalarda ortaktır.
- KiCad'de 1. sayfadaki bir kutuya çift tıklayınca o sayfa açılır.

## Klasörler

```
kicad/     KiCad 7 projesi: şema (7 sayfa, .kicad_sch), PCB (.kicad_pcb), proje/kurallar (.kicad_pro),
           projeye özel ayak izi kitaplığı (bldc_surucu.pretty + fp-lib-table)
uretim/    Üretim ve dokümantasyon çıktıları
  sema.pdf                     şema (7 sayfa A4; sayfa sayfa PNG önizlemeleri resimler/sema-1..7.png)
  pcb_katmanlar.pdf            7 sayfa: üst bakır, iç kat 1 (GND), iç kat 2, alt bakır, montaj, serigrafiler
  bldc_surucu_500w_gerber.zip  Gerber + Excellon delik dosyaları (PCB üreticisine bu gönderilir)
  gerber/                      aynı dosyaların açık hali
  malzeme_listesi.csv          BOM (77 kalem, 186 parça + takılmayan 6 snubber parçası sonda, adet 0; kondansatörlerin anma gerilimi ve tipi yazılı)
  denetim_raporu.txt           elektriksel tasarım denetiminin sonuçları (her üretimde yeniden hesaplanır)
  dizgi_konumlari.csv          dizgi (pick-and-place) koordinatları
  resimler/                    PNG önizlemeler
dokuman/   calisma_mantigi.docx: kartın çalışma mantığı (Word); blok şeması ve belgeyi üreten betikler
  3b_gorunum/                  kartın 3 boyutlu görünümü: kart_3b.html (döndürülebilir) ve 8 PNG görüntü
tools/     Tasarımı üreten betikler (aşağıda)
```

## Devre nasıl çalışır

Ayrıntılı anlatım (komütasyon, kalkış, korumalar, duruş, çalışma sırası): [`dokuman/calisma_mantigi.docx`](dokuman/calisma_mantigi.docx).

1. **Güç girişi (J1 → Q7 → VBUS):** 40 V, ideal diyot MOSFET'inden (Q7) geçip alt bakır
   yüzeydeki geniş VBUS dolgusuna girer. Doğru bağlantıda U7 (LM5050-1) Q7'yi tam iletimde tutar (1,5 mΩ);
   **+ ve − ters bağlanırsa Q7 kapalı kalır, karta akım girmez ve hiçbir parça zarar görmez.**
   TVS (D1) 53 V üstündeki darbeleri kırpar. Dönüş akımı iç kattaki kesintisiz GND düzleminden akar.
2. **Yarım köprüler:** Her faz için bir üst (VBUS → faz) ve bir alt (faz → şönt → GND) MOSFET. LM5109B,
   MCU'nun 3,3 V PWM sinyallerini 12 V kapı sürüşüne çevirir; üst MOSFET'in kapı gerilimi bootstrap
   (4R7 + ES1D + 1 µF) ile üretilir. Sürücü girişlerindeki 10 kΩ dirençler MCU resetteyken köprüyü kapalı tutar.
   **Ölü zaman (dead-time) yazılımda TIM1 ile verilir** — LM5109B'de çapraz iletim kilidi yoktur.
3. **Akım ölçümü:** Şönt gerilimi Kelvin uçlarından (NT1–NT6) alınır, MCU'nun dahili op-amp'ları ile
   20,1 kat yükseltilir ve 1,65 V ofsetlenir. Op-amp'ın (+) giriş bacağı aynı zamanda dahili karşılaştırıcıya
   bağlıdır; aşırı akımda PWM donanımsal olarak kesilir. Ayrıntı, hesap ve yazılımdan beklenenler:
   [Akım ölçümü](#akım-ölçümü-nasıl-çalışır-neye-güvenilir).
4. **Sensörsüz konum:** Faz gerilimleri 39k/2k2 bölücülerle ADC'ye gelir (BAT54S ile 0–3,3 V'a kenetli).
5. **Hız ayarı:** Pot gerilimi PB12'den okunur, yazılım bunu hız referansına çevirir. Pot beslemesi bir diyot
   ve dirençten geçtiği için pot üst ucu ≈ 3,0 V'tur (yazılım tam hızı 2,7 V'ta kabul etmelidir).
6. **Kumanda girişleri:** START ve YÖN klemensleri seri Schottky diyotla işlemciden ayrılmıştır; kontak GND'ye
   çekince giriş 0 olur, klemense yanlışlıkla +24 V verilirse diyot keser ve karta akım girmez.

## Kullanım yeri: koyun kırkma makinesi

Kart, koyun kırkma makinesinin motorunu sürmek için kullanılacak: kutu (trafo + bu kart), kablo ve içinde motor,
eksantrik, çatal, tarak ve bıçak bulunan el makinesi. Makinenin nasıl çalıştığını ve kartın oradaki görevini adım adım
gösteren, çevrilebilir 3 boyutlu anlatım `dokuman/kirkma_makinesi/` klasöründedir:

- `kirkma_makinesi.html` — tarayıcıda açılır; 5 adım, fareyle çevirme, çalıştır / durdur, pot ve sıkışma denemesi
- `kirkma_makinesi.mp4` — aynı anlatımın 49 saniyelik videosu
- `adim1.png` … `adim5.png` — adımların resimleri

Anlatım şematiktir (belirli bir markanın ölçüleri değildir). Bu uygulamanın karttan istedikleri: sürtünmeli yükle
kalkış, anahtar bırakılınca hızlı duruş ve **bıçak sıkışınca motorun hemen kesilmesi**; hızlı duruş için gereken fren
devresi Rev G'de eklendi (bkz. [Rev G](#rev-g-fren-devresi)).

## Bağlantılar

| Konnektör | Uçlar |
|---|---|
| **J1** güç girişi | sol kutup **+40 V**, sağ kutup **GND** (kartta yazılı) |
| **J2 / J3 / J4** motor | U / V / W — her klemensin iki kutbu da aynı fazdır (kalın kablo veya çift kablo için) |
| **J7** pot (10 kΩ lineer) | 1: pot üst ucu (≈ 3 V) · 2: orta uç · 3: GND |
| **J8** kumanda | 1: GND · 2: START · 3: YÖN · 4: GND — START ve YÖN, GND'ye kısa devre edilince aktif (kuru kontak / NPN). PLC'nin 24 V **PNP** çıkışı doğrudan sürmez (kart zarar görmez ama giriş çalışmaz); araya röle koyun |
| **J6** SWD (ST-LINK) | 1: 3V3 · 2: SWCLK · 3: GND · 4: SWDIO · 5: NRST |
| **J5** UART (3,3 V) | 1: 3V3 · 2: TX · 3: RX · 4: GND |

LED'ler: yeşil = 3,3 V var, mavi = durum (PC6), kırmızı = hata (PB10).

### MCU pin haritası (B-G431B-ESC1 ile aynı)

| İşlev | Pin | İşlev | Pin |
|---|---|---|---|
| PWM U üst / alt | PA8 / PC13 (TIM1 CH1 / CH1N) | BEMF U / V / W | PA4 / PC4 / PB11 |
| PWM V üst / alt | PA9 / PA12 (CH2 / CH2N) | BEMF bölücü anahtarı | PB5 |
| PWM W üst / alt | PA10 / PB15 (CH3 / CH3N) | Bara gerilimi | PA0 |
| Op-amp 1 (U) +/−/çıkış | PA1 / PA3 / PA2 | Pot | PB12 |
| Op-amp 2 (V) +/−/çıkış | PA7 / PA5 / PA6 | NTC sıcaklık | PB14 |
| Op-amp 3 (W) +/−/çıkış | PB0 / PB2 / PB1 | START / YÖN | PC10 / PC11 |
| UART TX / RX | PB3 / PB4 | LED durum / hata | PC6 / PB10 |
| SWDIO / SWCLK | PA13 / PA14 | Kristal 8 MHz | PF0 / PF1 |

## PCB üretimi

- **4 kat, FR-4, 1,6 mm.** Kat sırası: üst (parçalar + faz bakırları) · iç 1 (kesintisiz GND) · iç 2 (sinyal) · alt (VBUS dolgusu).
- **Dış katlarda 2 oz (70 µm) bakır isteyin**, iç katlarda mümkünse 1 oz. Faz akımı üst yüzdeki 8 mm'lik
  şeritlerden geçer: 1 oz ile 15 A'de yaklaşık 20 °C, 2 oz ile yaklaşık 10 °C ısınır (snubber yerinin yanında
  şerit 2,2 mm boyunca 5,6 mm'ye daralır; ek ısı ≈ 8 mW, `check_pcb.py` her üretimde ölçer). Giriş akımı klemensten
  Q7'ye iki yüzdeki bakırdan ve 10 geçiş deliğinden (via) gider (≈ 15 mm).
- En küçük yol / aralık 0,25 / 0,2 mm, en küçük via 0,6 mm ped / 0,3 mm delik — standart üretim sınırları içinde.
- Üreticiye `uretim/bldc_surucu_500w_gerber.zip` dosyasını gönderin.

## Montaj notları

- **Soğutucu şart.** MOSFET'ler kartın alt kenarında dik durur, metal sırtları kenara bakar; hepsi tek bir
  alüminyum çubuğa/soğutucuya vidalanır. Tam yükte MOSFET başına ≈ 1,5 W, toplam ≈ 9 W ısı çıkar;
  60 °C ortam için soğutucu ısıl direnci **5 °C/W veya daha iyi** olmalıdır (hesap: `uretim/denetim_raporu.txt`).
- **MOSFET sırtları elektriksel olarak canlıdır** (üst MOSFET'lerde +40 V, alt MOSFET'lerde faz gerilimi).
  Her MOSFET ile soğutucu arasına **izolasyon pedi + izoleli vida pulu** koyun; yoksa kısa devre olur.
- MOSFET'leri önce soğutucuya vidalayıp sonra lehimleyin; böylece bacaklar gerilmez.
- **Q7 (TOLL kılıf) ve U7 yüzey montajdır**; Q7'nin ısısı (tam yükte < 1 W) kart bakırına gider, soğutucuya
  bağlanmaz. Q7'nin altındaki büyük ped için fırın (reflow) ya da sıcak hava gerekir; havya ile lehimlenemez.
- **R80 ve R81 yatay takılır, gövde karttan en az 4 mm yüksekte durur** (delik aralığı 33 mm, delik 1,0 mm). En
  kolayı bacakları fabrikada bükülmüş parçayı almaktır (Vishay AC07, "EK 33 mm" ya da "DK LP 33 mm" bacak biçimi:
  gövde ekseni kendiliğinden 8 mm yukarıda kalır); düz bacaklı parça aynı ölçüyle bükülerek de takılır. Dirençler
  frenlemede ısınır ("SICAK YUZEY" yazısı): gövdeleri karta, birbirine ve kutunun duvarına değmemelidir.
- NT1–NT6 "net-tie" parça değildir, lehimlenecek bir şey yoktur (şöntün Kelvin ölçüm uçlarıdır).
- C1–C4 elektrolitiklerde kutup: **+ uç klemens tarafında** (serigrafide + işareti).
- Küçük dirençlerin/kondansatörlerin referansları serigrafide yoktur; `pcb_katmanlar.pdf` 5. sayfadaki
  montaj çizimini ve `dizgi_konumlari.csv` dosyasını kullanın.
- Serigrafideki her yazı parçasının **yanında** durur, altında değil; dizilmiş kartta hepsi okunur
  (`check_pcb.py` bunu her üretimde denetler).

## 3 boyutlu görünüm

`dokuman/3b_gorunum/kart_3b.html` dosyası kartın dizilmiş halini 3 boyutlu gösterir: tarayıcıda açılır, fareyle
ya da parmakla döndürülür, yakınlaştırılır; bir parçaya tıklayınca referansı ve değeri yazar, "Parçalar"
düğmesi çıplak kartı gösterir. Dosya tek başına çalışır: içinde hazır bir 3B kitaplığı yoktur, internete
bağlanmaz. Aynı klasördeki PNG'ler hazır açılardan alınmış görüntülerdir (genel, üstten, alttan, arkadan,
güç girişi, sürücü katı, denetleyici, çıplak kart).

| | |
|---|---|
| ![Üstten](dokuman/3b_gorunum/3b_ustten.png) | ![Alttan](dokuman/3b_gorunum/3b_alttan.png) |
| ![Güç girişi: J1, Q7, U7](dokuman/3b_gorunum/3b_guc_girisi.png) | ![Sürücü katı](dokuman/3b_gorunum/3b_surucu_kati.png) |

Neyin birebir, neyin yaklaşık olduğu:

- **Birebir:** kart ölçüsü ve delikler, her parçanın yeri ve yönü, pedler, yollar, bakır alanlar, lehim maskesi
  açıklıkları ve serigrafi — hepsi üretim dosyalarını (Gerber) üreten aynı KiCad dosyasından çizilir.
- **Kılıf ölçüsünde doğru, ayrıntıda genel:** parça gövdeleri KiCad'in 3B kitaplığındaki (CC BY-SA 4.0) kılıf
  modelleridir; üzerlerinde üretici yazısı / parça kodu yoktur, renkleri seçilen markaya göre değişebilir
  (ör. elektrolitik kondansatör, klemens).
- **Elle çizilen:** R80 / R81 fren dirençleri (KiCad kitaplığında bu parçanın modeli yoktur; üretici ölçülerinden çizildi). U2 için, açık pedi olmayan aynı gövdeli SOIC-8 modeli kullanıldı.
- **Üretim seçimine bağlı:** kart rengi (yeşil maske, beyaz yazı) ve ped kaplaması (kalay / HASL görünümü).
- **Çizilmeyen:** lehim, MOSFET soğutucusu ve vidaları, kablolar. MOSFET bacakları kesilmemiş boydadır.

Yeniden üretmek için: `tools/gorunum3b/uret.sh <KiCad 3B model klasörü>` (kicad-packages3d paketindeki
`3dmodels` klasörü; depoda yoktur). Betik `sahne.py` ile sahneyi ve kart dokularını üretir, `cek.js` ile
başsız tarayıcıda PNG'leri alır.

## İlk çalıştırma (yazılım yüklemeden önce)

1. MOSFET'leri takmadan önce kartı **akım sınırlı (≈ 100 mA) ayarlı kaynaktan** 24–40 V ile besleyin.
2. +12 V (C12 üstünde) ve +3,3 V (yeşil LED yanar) gerilimlerini ölçün.
3. ST-LINK ile J6'dan MCU'ya bağlanılabildiğini doğrulayın.
4. Ancak bundan sonra güç katını ve motoru bağlayın; ilk denemeleri akım sınırlı kaynakla ve düşük hızda yapın.

## Yazılım (sonraki adım)

Kartın pin dizilimi ST'nin B-G431B-ESC1 referans kartıyla aynı seçildi; bu sayede ST Motor Control
Workbench (MCSDK) sensörsüz FOC projesi küçük parametre değişiklikleriyle kullanılabilir. Pot → hız referansı,
START/YÖN girişleri ve hata LED'i için uygulama kodu ayrıca yazılacak. **Firmware bu teslimata dahil değildir.**

Donanımın yazılımdan beklediği ayarlar (kartın sağlamlığı bunlara bağlıdır):

| Ayar | Değer | Neden |
|---|---|---|
| Ölü zaman (TIM1) | ≥ 500 ns | LM5109B'de çapraz iletim kilidi yok; 10 Ω kapı direnciyle kapanma ≈ 300 ns |
| En büyük PWM doluluk oranı | ≤ %96, tamamlayıcı (complementary) PWM | üst kol bootstrap kondansatörü her periyotta tazelenmeli |
| Aşırı akım (karşılaştırıcı → TIM1 break) | 35 A; eşik **açılışta kalibre edilir**, karşılaştırıcı her anahtarlamadan sonra 3 µs körlenir | kalibrasyonsuz eşik ±7,5 A'e kadar sapar; körleme olmazsa şönt endüktansının iğnesi yanlış kesme yaptırır (bkz. [Akım ölçümü](#akım-ölçümü-nasıl-çalışır-neye-güvenilir)) |
| Aşırı gerilim: PWM'i kes | 52 V | TVS 53,3 V'ta iletime geçer; sürekli iletimde yanar |
| Düşük gerilim: çalışma | < 22 V | 12 V regülatörü 18–20 V'ta kapanır |
| Bara gerilimi ölçeği | 39k / 2k0 → 3,3 V = 67,6 V | (BEMF bölücüleri 39k / 2k2) |
| Akım ölçeği | 2 mΩ × 20,1 = 40,2 mV/A, sıfır = 1,65 V, aralık ±38,6 A | sıfır noktası her çalıştırmada ölçülüp düşülmeli (dirençler %1); örnekleme alt MOSFET iletimdeyken |
| Pot tam skala | 2,7 V | pot üst ucu ≈ 3,0 V |
| Duruş | frenleme akımı, bara 51 V'u geçmeyecek biçimde sınırlanır; fazlasını fren devresi harcar | fren devresi en çok ≈ 610 W ve duruş başına ≈ 56 J alır; aşılırsa bara yükselir ve 52 V'ta PWM kesilir |
| Fren karşılaştırıcısı (COMP3) | (+) girişi PA0, (−) girişi DAC (50,0 V → PA0'da 2,439 V), histerezis 20 mV, çıkışı PB7 (AF8) | eşik donanımda karşılaştırılır; yazılım takılsa da fren çalışır |
| Fren gözetimi | ortalama fren gücü ≤ 8 W; fren 0,3 s'den uzun kesintisiz açıksa COMP3 kapatılır ve hata verilir; bekçi zamanlayıcı (IWDG) açık | besleme 49 V'un üstündeyse fren sürekli iletimde kalır ve dirençler saniyeler içinde aşırı ısınır |
| Aşırı sıcaklık | NTC_ADC > 2,4 V (≈ 80 °C) uyarı, > 2,7 V (≈ 100 °C) dur | NTC MOSFET sırasının yanında |
| START girişi | seviye olarak okunur: 0 = kontak kapalı = çalış | kablo kopunca motor durur; kart üstü buton aynı girişe paralel, basılı tutulurken çalıştırır |
| PB4 (UART RX) | açılışta `UCPD1_DBDIS` kurulmalı, iç yukarı çekme açılmalı | PA10 (PWM) yüksekken işlemcinin içindeki 5,1 kΩ direnç PB4'ü GND'ye çeker (DS12589 not 6) |
| PC13 (TIM1_CH1N) | çıkış hızı “düşük” | bacak en çok 3 mA verir (DS12589 not 2); devrede 0,36 mA çekiliyor |

## Akım ölçümü: nasıl çalışır, neye güvenilir

![Faz U akım ölçümü (şema sayfası 4)](uretim/resimler/akim_olcumu.png)

Üç fazda aynı devre vardır (şema sayfaları 4, 5, 6 – "C · Faz akımı ölçümü"). Op-amp ayrı bir parça değildir,
işlemcinin (U1) içindedir; şemada kesik çizgili kutunun içine yalnızca anlaşılsın diye çizilmiştir.

| Aşama | Ne yapar | Sayı |
|---|---|---|
| Şönt R37 / R47 / R57 (2 mΩ) | Alt MOSFET'in kaynağı ile GND arasındadır; içinden geçen akımı gerilime çevirir | 15 A → 30 mV, 30 A → 60 mV |
| Kelvin uçları NT1–NT6 | Gerilim, akım taşımayan iki ince yolla şönt pedlerinin **iç kenarından** alınır; iki yol kart boyunca **yan yana** gider | lehim ve bakır direnci ölçüme karışmaz |
| Kaydırma R14 (40k2 → 3,3 V) | Akım sıfırken (+) girişi 80 mV'a taşır. Böylece ters yönlü akımda bacak eksiye inmez ve çıkış aralığın ortasında durur | 80,1 mV |
| Giriş koruması: R13 + R25 (2 × 499 Ω) ve ortalarında D18 (BAV199); V: R17, R26, D19; W: R21, R27, D20 | Şönt koparsa işlemci bacağına giden gerilimi ±1,25 V'ta tutar. Normalde yalnızca 998 Ω'luk giriş direncidir | bacak sınırı 4,0 V; diyot kaçağının ölçüme etkisi en kötü durumda 0,2 A |
| Yükseltme (U1 içindeki op-amp + R15, R16) | Farkı 20,1 kat yükseltir | **çıkış = 1,647 V + 40,2 mV/A × I** |
| Süzgeç C27 (470 pF), C28 (22 pF) | Anahtarlama iğnelerini bastırır | ≈ 350 kHz; ölçüm en geç 6,2 µs'de oturur |
| ADC (12 bit) | Op-amp çıkışını okur: U = PA2 (ADC1_IN3), V = PA6 (ADC2_IN3), W = PB1 (ADC1_IN12) | 1 adım = 0,02 A, aralık ±38,6 A |
| Karşılaştırıcı COMP1 / 2 / 4 | Op-amp'ın (+) bacağını bir DAC eşiğiyle karşılaştırır; aşılınca TIM1 "break" altı PWM'i yazılımı beklemeden kapatır | 1,951 mV/A; 35 A = 148,4 mV |

**Akımın yönü:** I > 0, akım alt MOSFET'ten şönt üzerinden GND'ye akarken (çıkış 1,65 V'un üstüne çıkar).
Köprüden motora giden akım, alt MOSFET iletimdeyken şöntten ters yönde geçer ve çıkışı 1,65 V'un altına indirir.

**Neden alt kolda ve neden üç şönt?** Şöntün bir ucu GND'de olduğu için 40 V'luk ortak mod gerilimi yoktur;
pahalı yalıtımlı ya da yüksek gerilimli akım yükselteci gerekmez. Bedeli: bir fazın akımı şöntten yalnızca o
fazın **alt MOSFET'i iletimdeyken** geçer, bu yüzden ADC, PWM'e eşzamanlı olarak tam o anda örneklemelidir.
Üç faz akımının toplamı sıfır olduğundan her an iki ölçüm yeter; üç şönt olması, yazılımın her an "penceresi"
en uzun iki fazı seçebilmesini sağlar. ST'nin B-G431B-ESC1 kartı da aynı yöntemi (üç alt kol şöntü, işlemcinin
içindeki op-amp ve karşılaştırıcılar) ve aynı bacakları kullanır.

### Hangi sayı nereden geliyor?

| | Durum |
|---|---|
| Kazanç 20,1 · sıfır 1,647 V · ölçek 40,2 mV/A · aralık ±38,6 A | **Hesap** (direnç değerlerinden), `check_design.py` her üretimde yeniden hesaplar |
| Op-amp giriş aralığı (0 … VDDA), çıkış salınımı (0,1 … 3,2 V), yük (155 µA ≤ 500 µA), bant genişliği (≥ 340 kHz) | **Veri sayfası** (ST DS12589 Rev 6, tablo 74) ile karşılaştırıldı |
| Bacaklar: OPAMP1/2/3 giriş-çıkışları, COMP1/2/4 girişleri, ADC kanalları | **Veri sayfası** bacak tablosu ile karşılaştırıldı; yanlış bağlantı denemesi (`test_check.py`) yakalanıyor |
| Kazanç hatası ≤ ±%2 (%1 dirençler; şöntün %1'i ayrıca). Sıfır kayması ≤ ±3,1 A: dirençler ±1,6 A + op-amp giriş ofseti (±3 mV) ±1,5 A | **Hesap** (en kötü 16 birleşim + veri sayfası sınırı); sıfır kayması açılışta ölçülüp düşülür, geriye sıcaklıkla ≈ 0,3 A kayma kalır. En kötü kartta bile aralık ±35,5 A |
| Kartta ölçüm uçlarının yeri ve iki hattın yan yana gitmesi | **Otomatik denetim** (`check_pcb.py`), şönt üreticisinin ped çizimine göre |
| Aşırı akım eşiğinin doğruluğu | Kalibrasyonsuz ±7,5 A'e kadar sapar (karşılaştırıcı ofseti −9/+3 mV, DAC ±5 adım) → **yazılım açılışta kalibre etmelidir**; kalibre edilince 35 ± 1,2 A |
| Şönt endüktansının (≤ 5 nH) anahtarlama anındaki iğnesi: (+) bacağında 0,33 V'a kadar, 1,9 µs'de söner | **Hesap, en kötü durum** → karşılaştırıcı 3 µs körlenmeli; gerçek değer prototipte osiloskopla ölçülmeli |
| Şönt açık devre olursa işlemci bacağındaki gerilim (≤ 1,25 V) ve akım (≤ 1,9 mA) | **Hesap + veri sayfası** (Infineon BAV199: 150 mA'de en çok 1,25 V; ST DS12589: bacak en çok 4,0 V, eksi yönde 5 mA) |
| Kıskaç diyodunun kaçağından gelen ölçüm hatası: 85 °C'de 30 A'de ≤ 0,12 A, 38,6 A'de ≤ 0,20 A | **Hesap, en kötü durum** (veri sayfasının en büyük kaçak değeri); tipik kaçak bunun çok altındadır. BAV199 yerine sıradan diyot (BAV99, BAT54S) **takılmamalıdır** |
| Gerçek kazanç (şönt + lehim + dirençler), gürültü, ısınınca sıfır kayması | **Prototipte ölçülecek**: bilinen bir DC akımla tek nokta kazanç ölçümü yeterlidir |

### Yazılımın yapması gerekenler (donanım bunlara göre kuruldu)

1. Op-amp'lar dış dirençli ("standalone") kipte, girişler VINP0 / VINM0 (PA1/PA3, PA7/PA5, PB0/PB2), çıkış bacakta.
2. ADC, TIM1 ile tetiklenir ve akımı **alt MOSFET iletimdeyken**, anahtarlamadan en az 6,2 µs sonra örnekler
   (20 kHz'te periyot 50 µs). U ve W aynı ADC'dedir (ADC1); art arda örneklenir, V ADC2'dedir.
3. Açılışta, PWM kapalıyken her kanalın sıfır noktası ölçülüp saklanır (beklenen 1,647 V; dirençler ± 65 mV,
   op-amp ofseti ± 62 mV). **Ölçülen değer 1,65 V ± 0,2 V dışındaysa yazılım çalışmayı reddeder:** şönt bağlı
   değilse (soğuk lehim, kopma) çıkış 3,3 V'a dayanır; böylece kopuk şöntle hiç anahtarlama yapılmaz.
4. Aşırı akım eşiği açılışta kalibre edilir: DAC taranır, karşılaştırıcının döndüğü kod "sıfır akım kodu"dur;
   eşik = sıfır akım kodu + 2,42 adım × amper (35 A için + 85 adım).
5. Karşılaştırıcı çıkışı her anahtarlamadan sonra 3 µs körlenir (TIM1 körleme girişi ya da "break" süzgeci).
6. Bu yöntem **faz ucunun toprağa kısa devresini görmez** (akım şöntten geçmez); o arızada yalnızca dış sigorta korur.

## Rev J: bölgelere ayrılmış yerleşim

(Rev I atlandı: baskıda "I" harfi "1" ile karışır.)

Rev H'de fren devresi, işlemcinin ölçüm devreleri ile besleme girişi arasında kalmış, parçalar iç içe girmişti. Bu
incelemede her parçaya "hangi işe ait, o iş kartın neresinde" diye bakıldı ve kart soldan sağa beş bölgeye ayrıldı.
**Devre şeması değişmedi** (aynı 192 parça, aynı bağlantılar); değişen yalnız yerleşim, fren direncinin montaj biçimi
ve kart boyudur.

| Bölge | Yeri (x, mm) | İçindekiler |
|---|---|---|
| Kumanda | 0 – 45 | İşlemci, akım / BEMF / pot ölçüm süzgeçleri, programlama ve kumanda konnektörleri |
| Ayırma şeridi | 45 – 52 (üst yarı) | Boş; kenarında yalnız bara gerilimi bölücüsünün üst direnci (R1) durur |
| Giriş ve besleme | 46 – 72 | J1, ters bağlantı koruması (U7, Q7), C1, TVS, 12 V ve 3,3 V besleme |
| Güç katı | 73 – 160 | Üç faz dilimi (sürücü, iki MOSFET, şönt), bara kondansatörleri, motor klemensleri |
| Fren | 160 – 180 | U8 → Q8 → anahtarlama bakırı → R80, R81; D21 |

| # | Bulgu (Rev H) | Yapılan |
|---|---|---|
| 1 | Fren devresi işlemcinin yanındaydı: R81'in bir ucu W fazı akım ölçüm hücresinin içine giriyor, BEMF_U ölçüm hattı (alt yüz) fren anahtarlama pedinin **0,38 mm** yanından geçiyordu; U8 işlemcinin süzme kondansatörlerine komşuydu | Fren, kartın sağ ucunda kendi bölgesine taşındı. Anahtarlama bakırı ile en yakın ölçüm pedi arası artık **18 mm**. İşlemcinin fren çıkışı (PB7) tek bir mantık hattıyla oraya gider |
| 2 | Fren dirençleri dikti: 31 mm yüksek, tek bacak üstünde. Üreticinin belgesinde böyle bir montaj biçimi yoktur; titreşen bir makinede bacak zamanla yorulur | Dirençler **yatay**, üreticinin kendi bacak biçimiyle (delik aralığı 33 mm, gövde ekseni karttan 8 mm yukarıda — Vishay 28730, sayfa 10). Yükseklik ≈ 12 mm; kartın en yüksek parçası yine kondansatörlerdir (25 mm). Ayak izi projeye özeldir: `kicad/bldc_surucu.pretty` |
| 3 | Sıcak çalışan dirençler C1 elektrolitiğine 7 mm uzaktaydı | En yakın elektrolitiğe (C4) **10,7 mm**, en yakın başka parçaya 5,3 mm. Bunun için C4 sıranın 4,5 mm yukarısına alındı |
| 4 | Giriş MOSFET'i Q7 ile motor klemensi J2 arasında 0,11 mm vardı | Giriş grubu (J1, U7, Q7) 2 mm sola alındı: aralık 2,1 mm. Takılan parçalar arasında en dar aralık artık 0,19 mm |
| 5 | Bara gerilimi bölücüsünün üst direnci R1, 12 V dönüştürücünün (U2) yanındaydı; ölçüm hattı (fren eşiği de bu hattan okunur) dönüştürücünün içinden geçmek zorundaydı. Yeni yerleşimin ilk çiziminde bu hattın bir geçiş deliği anahtarlama bakırına 0,4 mm yakın çıktı; yeni yerleşim denetimi yakaladı | R1 ayırma şeridine, bara bakırının kenarına alındı: ölçüm hattı dönüştürücüye uğramadan işlemciye gider. R7 de çevrildi (anahtarlama ucu ölçüm hücresine değil entegreye bakar). Üst yüzde anahtarlama bakırı ↔ ölçüm bakırı: 7,0 mm (Rev H'de 6,1 mm) |
| 6 | "HATA" LED yazısı ile "DIS SIGORTA SART: 20A" yazısı aynı satırda bitişikti ("HATA DIS SIGORTA SART" diye okunuyordu) | Sigorta yazısı iki satır hâlinde J1'in soluna alındı |
| 7 | Sağdaki orta montaj deliği yeni fren bölgesine denk geliyordu | W fazı ile fren arasına alındı (156,5 ; 35). Sağ üst delik yeni köşede (176 ; 4) |

**Bedeli:** kart 162 mm'den **180 mm**'ye uzadı (alan %11 arttı; tahmini PCB maliyeti kart başına + 0,3–0,6 USD, 100 adet
için tahmindir). **Montaj deliklerinin yeri değişti**; kutu ya da taşıyıcı Rev H ölçüsüne göre hazırlandıysa uymaz.

**Kalıcı denetim:** `check_pcb.py` artık her üretimde yerleşimi de ölçer ve sınır aşılırsa üretim dosyalarını
çıkarmaz: fren direnci ↔ elektrolitik ≥ 10 mm, fren direnci ↔ başka parça ≥ 4 mm, fren anahtarlama bakırı ↔ ölçüm
ağları ≥ 10 mm, 12 V dönüştürücünün anahtarlama bakırı ↔ ölçüm ağları ≥ 3 mm, takılan iki parça arası ≥ 0,10 mm.

**Denenip vazgeçilen:** W fazı ölçüm hücresini 1 mm sola kaydırmak. İşlemcinin sağındaki geçiş kanalını daralttı ve
yollar çizilemedi; geri alındı.

**Yapılmayan (öneri):** üretim testi için test noktaları (3V3, 12 V, bara, akım ölçüm çıkışları) hâlâ yok; ayırma
şeridinde yerleri var.

Kart yeniden yönlendirildi. **Rev H ve öncesinin Gerber / PCB dosyaları kullanılmamalıdır.**

## Rev H: sigortasız giriş ve yerleşim incelemesi

> Fren devresinin yeri ve fren dirençlerinin montajı Rev J'de değişti; aşağıda bunlarla ilgili ölçüler Rev H'ye aittir.

**1. Sigorta kaldırıldı** (ürün sahibinin kararı). Giriş klemensi doğrudan ideal diyot MOSFET'ine (Q7) gider.

- Karta sigorta konmadığı için **besleme hattında 20 A, en az 60 V DC anmalı, kesme kapasitesi ≥ 1 kA bir sigorta
  bulunmalıdır**; bu, kartın iki yüzüne de yazıldı ("DIS SIGORTA SART: 20A"). Trafolu beslemede en ucuz ve en güvenli
  yer trafo ile doğrultucu arasıdır (AC tarafı) ya da trafonun primeridir.
- Sigortanın işi parçaları korumak değil, yangını önlemektir: bir MOSFET ya da TVS kısa devre olduğunda akımı kesecek
  başka bir şey yoktur. Kart sigortasız bir kaynağa bağlanırsa bu koruma yoktur.
- Kazanç: 32 mm'lik sigorta ve klipsleri (≈ 2,5–6 USD) gitti, giriş akımının yolu ≈ 60 mm'den ≈ 15 mm'ye indi,
  işlemcinin üstündeki bölge boşaldı.

**2. Yerleşim incelemesi.** Parçalar arası uzaklık (her parçanın kılıf sınırı arasındaki boşluk) ölçüldü, güç ve
işaret yolları sırasıyla izlendi.

| # | Bulgu | Yapılan |
|---|---|---|
| 1 | Fren devresi, sigorta ile işlemci arasına sıkıştırılmıştı: 9 parça çiftinde boşluk 0,01–0,10 mm (U8–sigorta, Q8–C80, D21–C1, D21–R81 …) | Sigortadan boşalan alan kullanıldı: U8, Q8 ve kapı parçaları 1,7–2,5 mm yukarı alındı, C81 U8'in besleme bacaklarının hemen üstüne kondu, D21 ve R81 kaydırıldı. Bu bölgede en küçük boşluk artık 0,2 mm (iki direncin gövdeleri arası 2,2 mm) |
| 2 | Her fazda bootstrap kondansatörü ve PWM çekme dirençleri sürücü entegresine 0,07–0,12 mm; C79–U7 0,07 mm; C22–R26 ve FB1–R18 0,14 mm | 0,1–0,2 mm kaydırıldı. Takılmayan snubber yerleri (0,08 mm) ve J2–Q7 (0,11 mm) dışında bütün boşluklar ≥ 0,15 mm |
| 3 | Dördüncü montaj deliği (H4) kartın üst kenarının ortasına yakın, simetrisiz bir yerdeydi; sol üst köşe desteksizdi | H4 sol üst köşeye alındı (4 mm, 4 mm); sağ üst köşedeki H2 ile simetrik. SWD konnektörü 5,5 mm, UART konnektörü 4,5 mm aşağı kaydı |
| 4 | Giriş akımı klemensten sigortaya gidip alt yüzden geri dönüyordu (≈ 60 mm, işlemcinin 7 mm üstünden) | Klemens Q7'nin hemen yanında: akım doğrudan geçer; işlemcinin üstünden güç akımı geçmez |
| 5 | D14 ve C73, Rev G'de yer açmak için 0,3–0,4 mm kaydırılmıştı | Asıl yerlerine döndü |
| 6 | Kart adı yazısı parçaların arasında, okunması güç bir yerdeydi | Sol üstteki boş alana alındı |

**İncelenip değiştirilmeyenler** (bilerek böyle):

- **Güç akışı sırası doğru:** klemens → Q7 → C1 → alt yüz bara dolgusu → her fazın kendi kondansatörü ve yarım
  köprüsü → üst kenardaki motor klemensi. Her yarım köprünün yanında seramik kondansatör (C43 / C44) var; elektrolitikler
  MOSFET'lerden 30 mm uzakta.
- **Fren dirençleri** (R80, R81) C1'e ≈ 7 mm, işlemcinin gövdesine ≈ 15 mm, en yakın küçük parçaya (D14) ≈ 2,5 mm uzakta. Ortalama ısı küçük
  (≤ 8 W, tipik < 1 W) olduğu için kabul edildi; daha uzağa taşımak için kartın büyümesi gerekir. Prototipte arka arkaya
  frenlemede çevre sıcaklığı ölçülmelidir.
- **Fren anahtarlama düğümü** W fazı akım ölçüm hücresine 0,8 mm yakın (R81'in ucu ↔ R22). Altında kesintisiz GND düzlemi (0,2 mm) olduğu
  için aradaki kapasite çok küçüktür; prototipte fren çalışırken akım ölçümündeki gürültüye bakılmalıdır.
- **Bara bölücüsünün üst direnci** (R1) düşürücünün (U2) yanında (Rev J'de ayırma şeridine alındı), alt direnci ve kondansatörü işlemcinin yanındadır:
  uzun hat düşük empedanslıdır (2 kΩ) ve ucunda süzülür. Akım ölçüm ve BEMF bölücüleri de aynı düzendedir.
- **Kristal, süzme kondansatörleri, bootstrap parçaları, kapı dirençleri, şönt ve Kelvin uçları** ait oldukları
  bacağın yanındadır (`check_design.py` ve `check_pcb.py` her üretimde denetler).
- **Konnektörler kenarlarda:** güç ve motor üstte, kumanda ve pot sol altta, programlama solda; MOSFET'ler soğutucu
  için alt kenarda.

**Öneri (yapılmadı):** üretim testini kolaylaştırmak için GND, 3,3 V, 12 V ve bara için ölçüm noktaları (test pedi)
eklenebilir; maliyeti yoktur.

Kart yeniden yönlendirildi. **Rev G Gerber / PCB dosyaları kullanılmamalıdır.**

## Rev G: fren devresi

Motor koyun kırkma makinesinde kullanılacak ve hızlı durması gerekiyor. Frenlenen motor jeneratör gibi çalışır ve
enerjiyi baraya geri basar; trafolu besleme bunu geri alamaz, dört bara kondansatörü de 40 V'tan 52 V'a kadar yalnızca
≈ 2 J alabilir. Rev G'ye kadar bu durumda yazılım 52 V'ta PWM'i kesiyor, motor serbest kalıyordu.

**Devre** (şema sayfa 7, bölüm D):

| Parça | Görevi |
|---|---|
| R80, R81 — 2 × 8,2 Ω, 7 W tel sargılı (Vishay AC07), paralel = 4,1 Ω, **yatay montaj** (Rev J) | Frenleme enerjisini ısıya çevirir |
| Q8 — Si4190ADY (100 V, 8,8 mΩ, SO-8) | Dirençleri baraya bağlar |
| D21 — ES1D | Dirençlerin endüktansı için serbest geçiş diyodu |
| U8 — LM5109B (yalnız alt çıkışı), R82 10 Ω, R83 10 kΩ, C81, C82 | İşlemcinin 3,3 V'luk çıkışını 12 V'luk kapı sürmesine çevirir |
| R84 — 10 kΩ | İşlemci resetteyken freni kapalı tutar |
| R1, R2 — bara bölücüsü %1 → **%0,1**; C5 100 n → 10 n | Fren eşiği 48 V (en yüksek besleme) ile 52 V (aşırı gerilim kesmesi) arasına sığmalı |

Eşiği işlemcinin içindeki karşılaştırıcı (COMP3) donanımda izler: (+) girişi bara ölçümünün yapıldığı PA0, çıkışı
PB7'dir. Yazılım eşiği bir kez kurar; ondan sonra fren, yazılım takılsa bile çalışır.

**Boyutlandırma** — istenen "hesaplanandan biraz büyük" olması:

| | Hesaplanan ihtiyaç | Kartta olan |
|---|---|---|
| Tepe fren gücü | motorun tam elektrik gücü 588 W | **610 W** (50 V'ta 12,2 A) |
| Duruş başına enerji | ≈ 34 J (**varsayım**: dönen kütle 5 kg·cm², 3500 d/dk) | **56 J** (2 × 28 J, üretici darbe grafiğinden) ≈ 1,65 katı |
| Ortalama güç | dakikada bir duruşta ≈ 0,6 W | 8 W'a kadar (56 J'lük duruş en sık 7 saniyede bir) |

- **Varsayım önemlidir.** Motorun ve milin ataleti bilinmiyor; 5 kg·cm² benim kabulümdür. Gerçek değer bunun 1,6
  katını aşıyorsa dirençler tek duruşta fazla zorlanır. Prototipte tam devirden frenlemede dirençlerin sıcaklığı ve
  bara gerilimi ölçülmelidir.
- Enerjinin bir bölümü zaten makasın sürtünmesinde ve motor sargısında harcanır; dirence düşen pay hesaplanandan azdır.
- **Besleme 48 V'u aşmamalıdır.** Fren 49–51 V arasında açılır (toleransla); trafonun boşta gerilimi bunun üstündeyse
  dirençler sürekli iletimde kalır ve saniyeler içinde aşırı ısınır. Yazılım bunu izleyip freni kapatmalıdır.
- Q8 kısa devre olursa da aynı şey olur; dirençlerin kaplaması alev almaz tiptedir, 20 A'lik sigorta bu akımda atmaz.
- Değerler üretici belgelerinden doğrulandı (Vishay 28730 darbe grafikleri, 63826, 88586; TI LM5109B; ST RM0440).
  Dirençlerin darbe enerjisi grafikten okunmuştur (okuma payı ≈ %20).
- **Maliyet:** marka parçalarla 100 adetlik fiyatlarla kart başına ≈ 5–6,5 USD (dirençler ≈ 3, Q8 ≈ 1–1,5, U8 ≈ 0,6–1,
  diğerleri ≈ 0,3). Bu, başta verdiğim ≈ 1–1,5 USD tahmininin çok üstündedir. Kartta 9 mm'ye kadar gövdeli başka marka
  7 W tel sargılı dirençlere yer vardır; eşdeğer ucuz parçalarla ≈ 2–3 USD'ye inebilir, ama darbe enerjisi (direnç
  başına ≥ 28 J) veri sayfasından doğrulanmalıdır.
- Fren devresi eski sigorta yerine kondu. Kart yeniden yönlendirildi. **Rev F Gerber / PCB dosyaları kullanılmamalıdır.**
  (Rev H'de sigorta kaldırıldı ve bu bölge yeniden düzenlendi.)

## Rev F: ucuz sigorta

> Rev H'de kart üstündeki sigorta tümüyle kaldırıldı; bu bölüm geçmiş kaydı olarak duruyor.

Maliyeti düşürmek için yapıldı. Rev E'deki 58 V DC anmalı bıçak sigorta ve kart yuvası az adette ≈ 9–14 USD tutuyordu;
ayrıca yuvanın gerilim değeri satıcılarda çelişkiliydi (32 V / 80 V) ve karttaki 2 ayaklı yuva yerinin seçilen parçaya
uyduğu doğrulanamamıştı.

| | Rev E | Rev F |
|---|---|---|
| Sigorta | 20 A bıçak (ATO boyu), 58 V DC | **20 A seramik tüp, 6,3 × 32 mm, hızlı, 250 V AC / 125 V DC** — Eaton Bussmann `ABC-20-R` |
| Tutucu | kart yuvası `178.6165.0001` | **2 adet kart klipsi**, 30 A — Littelfuse 122 serisi `01220088Z` |
| Kesme kapasitesi | belirsiz | 10 kA (125 V DC'de) |
| Erime I²t | belirsiz | 551 A²s (kondansatör dolma darbesi 154 A²s = %28) |
| Az adette fiyat (tahmin) | ≈ 9–14 USD | ≈ 2,5–6 USD |

- **Yeri değişti.** 32 mm'lik sigorta eski yere sığmadığı için giriş klemensinin soluna, kartın üst kenarına yatay
  kondu. Akım, uzaktaki klipsten alt yüzdeki 8 mm'lik bakırla geri gelir (klipsin altında 5,5 mm). H4 montaj deliği
  0,5 mm yukarı alındı (klipsle arası 1,4 mm), C20 ve R10 1,1 mm aşağı kaydı, kart adı yazısı eski sigorta yerine taşındı.
- **Değerler satıcı listelerinden alındı.** Eaton ve Littelfuse siteleri otomatik erişimi reddettiği için veri
  sayfaları açılamadı; birkaç satıcının listesi birbirini tutuyor. **Siparişten önce sigortanın (125 V DC, 10 kA) ve
  klipsin (30 A, ayak aralığı) veri sayfasına bakın.** Klips için bir satıcı ayak aralığını 7,1 mm, KiCad ayak izi
  7,62 mm veriyor; karttaki delikler 2,54 mm olduğu için ikisi de oturur, ama **ilk prototipte takarak doğrulayın.**
- **Cam gövdeli ya da DC anma gerilimi yazmayan 6,3 × 32 mm sigorta kullanılmaz** (bara 40–59 V; ark sönmeyebilir).
  Başka markanın eşdeğeri alınacaksa aranacak değerler: seramik gövde, 20 A, en az 60 V DC, kesme ≥ 1 kA, I²t ≥ 530 A²s.
- **Hızlı tip seçildi**, çünkü DC anma değeri yazan odur. Kart, gerilim altındaki sert bir kaynağa (devre direnci
  10 mΩ'un altı) takılırsa dolma darbesi sigortayı attırabilir; besleme trafonun primerinden açılıp kapatılmalıdır.
- Sigorta tam yükte ≈ 1 W ısınır ve işlemciye 7 mm uzaklıktadır; **prototipte sigorta ve işlemci sıcaklığı ölçülmelidir**
  (rapordaki %82 uyarısı bunu kapsar).
- Kart yeniden yönlendirildi. **Rev E Gerber / PCB dosyaları kullanılmamalıdır.** (Rev G'de yeniden yönlendirildi.)

## Rev E: giriş koruması ve snubber yeri

İki soru üzerine yapıldı: "şönt koparsa işlemcinin op-amp'ını yakar mıyız?" ve "snubber ekleyelim mi?".
Ayrı bir akım ölçüm yükselteci (INA240 sınıfı, kart başına ≈ 5–8 USD) maliyet nedeniyle **eklenmedi**.

**1. Şönt koparsa ne olurdu?** Normalde ölçüm noktasını GND'ye yakın tutan şöntün kendisidir (30 A'de 60 mV).
Şönt açık devre olursa (soğuk lehim, çatlak) o nokta alt MOSFET iletime girince ≈ 12 V'a, MOSFET de kısa devre ise
bara gerilimine çıkar; serbest dolaşım akımında eksiye iner. Rev D'de arada yalnızca 1 kΩ vardı ve işlemcinin bu
bacaklarında beslemeye doğru koruma diyodu yoktur (en çok 4,0 V): işlemci de yanardı. **RC (snubber) bunu önlemez**;
önleyen, gerilimi sınırlayan bir kıskaçtır:

| Değişiklik | Neden |
|---|---|
| 1 kΩ giriş direnci ikiye bölündü: R13 + R25, R17 + R26, R21 + R27 (2 × 499 Ω) | Toplam direnç ve dolayısıyla kazanç aynı kalır (sıfır noktası 1,650 → 1,647 V) |
| İki direncin ortasına düşük kaçaklı çift diyot: D18, D19, D20 (BAV199), GND'ye ters paralel | Düğümü ±1,25 V'ta tutar: işlemci bacağı ≤ 1,25 V (sınır 4,0 V), eksi yönde bacak akımı ≤ 1,9 mA (sınır 5 mA) |
| Yazılım şartı: açılışta sıfır ölçümü 1,65 V ± 0,2 V dışındaysa çalışma | Şönt daha baştan bağlı değilse hiç anahtarlama yapılmaz (parça maliyeti yok) |
| Üretim denetimi: enerji vermeden önce her alt MOSFET'in kaynağı ile GND arası < 0,1 Ω ölçülür | Lehimlenmemiş şönt kart çalıştırılmadan yakalanır |

- Maliyet: 3 diyot + 3 direnç, kart başına ≈ 0,15–0,30 USD (adede göre; tahmindir, fiyat siparişte teyit edilmeli).
  Sıfır maliyet istenirse D18–D20 takılmayabilir (kart değişmez); o zaman işlemciyi yalnızca açılış denetimi ve
  üretim ölçümü korur, çalışırken kopan şönt işlemciyi de yakabilir.
- Diyot **BAV199 olmalıdır** (düşük kaçaklı). Sinyal amper başına 2 mV olduğu için sıradan diyotun (BAV99, BAT54S)
  kaçağı ölçümü amperlerce bozar; BAV199 ile en kötü durumda 0,2 A (85 °C, 38,6 A).
- Bu koruma **işlemciyi** korur. Şönt çalışırken koparsa kapı sürücüsü ya da MOSFET yine zarar görebilir; kart
  onarılır ama işlemci ve onun yönettiği korumalar ayakta kalır.

**2. Snubber.** Her fazda, faz ucundan GND'ye bir direnç + kondansatör için **yalnızca yer** bırakıldı
(R39 + C45, R49 + C55, R59 + C65; şöntün GND geçiş deliklerinin yanında). Parçalar **takılmaz**, maliyeti sıfırdır.

- Tasarım, faz ucundaki anahtarlama sıçramasını 20 V varsayıyor (arıza durumunda 58,9 + 20 = 79 V; kapı sürücüsünün
  sınırı 90 V). Bu varsayım prototipte osiloskopla ölçülür. Sıçrama 20 V'u aşarsa ya da EMC ölçümünde çınlama sorun
  çıkarırsa parçalar takılır; kart yeniden çizilmez.
- Değerler ölçülen çınlama frekansından hesaplanır. Malzeme listesindeki 4,7 Ω (1206) + 1 nF / 100 V C0G yalnızca
  başlangıç önerisidir (takılırsa direnç 69 mW ısınır).
- Snubber frenlemede baranın yükselmesini ve şönt kopmasını **çözmez**; onlar ayrı konulardır.

**3. Yerleşim.** Akım ölçüm dirençleri işlemcinin altında üç hücre halinde yeniden dizildi; kart yeniden
yönlendirildi. **Rev D Gerber / PCB dosyaları kullanılmamalıdır.** (Rev F'de yeniden yönlendirildi.)

## Rev D: akım ölçüm hatları

Akım ölçümü "anlaşılmıyor, yanlış olabilir" eleştirisi üzerine baştan, bağımsız olarak denetlendi.

**Doğru çıkanlar:** devre (kaydırmalı fark yükselteci), direnç değerleri, kazanç / sıfır / ölçek hesabı, işlemci
bacakları, op-amp ve karşılaştırıcı sınırları, akımın yönü. Şemada ve malzeme listesinde **değişiklik yoktur**.

**Düzeltilenler:**

| # | Bulgu | Sonucu ne olurdu | Rev D'de |
|---|---|---|---|
| 1 | Kartta ölçüm uçları şönt pedlerinin **yanından** alınmıştı; şönt üreticisi (Bourns CSS2H-2512 veri sayfası) pedlerin **iç kenarından, ortadan** alınmasını ister | Pedin bakırı ve lehim ölçüme karışır (kazanç hatası), şönt endüktansının iğnesi büyür | NT1–NT6 pedlerin iç kenarına taşındı; uçlar şöntün altından çift olarak çıkıyor |
| 1b | Şönt pedleri genel "2512" ölçüsündeydi (1,2 × 3,35 mm, aralık 4,7 mm); üretici 1,80 × 3,40 mm, aralık 3,40 mm çizer | 30 A taşıyan lehim yüzeyi gereğinden küçük kalır | Pedler üreticinin ölçüsüne getirildi (lehim yüzeyi ≈ %50 büyüdü) |
| 2 | Bir şöntün iki ölçüm hattı kartta **ayrı güzergâhlardan** gidiyordu (aralarında kalan alan U: 3 cm², V: 15 cm², W: 26 cm²) | Aradaki alan, yanındaki motor akımlarının manyetik alanını toplar: ölçüme PWM frekansında gürültü biner | Yönlendirici bu altı hattı önce ve **çift olarak** çiziyor (yan yana, aynı katmanda, anahtarlamalı regülatörden uzak); aradaki alan artık (Rev H yönlendirmesinde) U: 0,52 cm², V: 0,65 cm², W: 0,65 cm²; `check_pcb.py` her üretimde denetliyor |
| 3 | Şemada op-amp çizilmemişti; dirençler yalnızca etiketlere gidiyordu | Devre okunamıyordu | Her faz sayfasına op-amp, bacak adları, formüller ve akım yönü eklendi |
| 4 | Belgede bir yerde "±41 A", başka yerde "±39 A" yazıyordu | Tutarsızlık | Doğrusu ±38,6 A (çıkış 0,1 … 3,2 V); her yerde düzeltildi |
| 5 | "Aşırı akım ≤ 35 A" ifadesi eşiğin doğruluğunu söylemiyordu | Kalibrasyonsuz eşik 27–43 A arasında bir yerde olabilirdi (yanlış kesme ya da geç kesme) | Kalibrasyon ve körleme şartı hesaplandı, yazılım şartlarına eklendi |

![Ölçüm hatları: önce ve sonra](dokuman/akim_olcum_hatlari.png)

- Kart yeniden yönlendirildi; **Rev C Gerber / PCB dosyaları kullanılmamalıdır.** (Rev E'de yeniden yönlendirildi; geçerli dosyalar bu depodakilerdir.)
- Bu değişiklikler kartı "kesin çalışır" yapmaz: akım ölçümünün gerçek kazancı, gürültüsü ve aşırı akım kesmesi
  ilk prototipte ölçülmelidir (bkz. [Satıştan önce](#satıştan-önce-yapılması-gerekenler)).

## Rev C: ters besleme koruması

Girişe artı hattında bir "ideal diyot" eklendi: **Q7** (Infineon IPT015N10N5, 100 V, 1,5 mΩ, TOLL kılıf) ve onu
süren **U7** (TI LM5050MK-1). Ek parçalar: D15, D16, D17 (BAT46W), R70 (100 Ω), C79 (100 nF / 100 V),
C80 (2,2 µF / 100 V) — toplam 8 parça.

| Durum | Ne olur |
|---|---|
| Doğru bağlantı | Akım önce Q7'nin gövde diyodundan geçer, bara dolar; U7 kapıyı girişin 9–14 V üstüne çıkarır ve Q7 tam iletime geçer. 16,3 A'de en çok 0,9 W ısı (soğutucu gerekmez); aynı akımda bir diyot ≈ 9 W harcardı |
| Ters bağlantı | Q7'nin kaynağı eksiye gider; U7'nin GND bacağı D15 ile girişi izler, D16 onu kart GND'sinden ayırır, kapı kaynakta kalır → Q7 kapalı, gövde diyodu ters yönde. Kart enerjilenmez; D17 barayı −0,3 V'ta tutar. Bağlantı düzeltilince kart çalışır |
| Bara > giriş (frenleme, besleme kesilmesi) | U7 Q7'yi < 1 µs'de kapatır; enerji kaynağa geri akmaz |

Neden bu çözüm: seri diyot ≈ 9–13 W ısıtır; sigortayı attıran ters paralel diyot her yanlış bağlantıda sigorta
(ve çoğu kez diyot) değiştirtir; kendi kendini süren MOSFET devreleri bara kondansatörleri doluyken ters
bağlantıda açık kalır. 65–75 V sınıfı ideal diyot denetleyicileri (ör. LM74700) burada **kullanılamaz**: TVS darbede
77 V'a, gerilim altında ters çevirmede MOSFET üzerindeki gerilim 96 V'a çıkar; bu yüzden 100 V'luk LM5050-1 seçildi.

**Bilinmesi gerekenler**

- U7'nin GND bacağındaki D15/D16 düzeni TI'nin veri sayfasındaki ters giriş şemasından (SNVS629F, Şekil 29)
  türetilmiştir; birebir bir referans tasarım değildir. **Prototipte denenmelidir:** ters bağlama (soğuk),
  çalışırken besleme çıkarılıp hemen ters takma, besleme uçlarının kısa devre edilmesi.
- En kötü durumda (bara 48 V doluyken −48 V giriş) Q7, U7, C79 ve D15–D17 üzerinde 96 V oluşur; parçalar
  100 V'luktur. Pay azdır: **besleme 48 V'u geçmemelidir** (zaten TVS nedeniyle sınır buydu).
- Q7 ters akımı da kestiği için frenleme enerjisi kaynağa dönemez (trafolu/doğrultuculu beslemede zaten
  dönemiyordu); bara kondansatörlerinin ≈ 2 J sınırı aynen geçerlidir.

### Rev C serigrafi düzeltmesi

Kartın 3 boyutlu görünümü çizilirken serigrafide kusurlar görüldü: alt yüzdeki başlık yazısı C1–C3'ün lehim
pedlerinin üstüne geliyordu (üretici bu kısımları keser, yazı eksik basılırdı); üst yüzde U1, Q7, R37/R47/R57
referansları kendi parçalarının, U2 referansı L1'in altında kalıyordu; C1 referansı Rev C'de eklenen Q7'nin
pedine denk gelmişti; "+40V", "GND" ve U / V / W yazıları klemens gövdelerinin kenarına, Q1–Q6 referansları
MOSFET'lerin altına ve kart kenarına taşıyordu. KiCad'in serigrafi kuralları projede kapalı olduğu için
(kitaplık kılıfları bu kuralları onlarca kez tetikliyor) bunlar DRC'de görünmemişti.

- Bütün bu yazılar parçaların yanındaki boş yerlere taşındı; "GND" yazısına yer açmak için D16 2,5 mm
  kaydırıldı ve kart yeniden yönlendirildi (şema değişmedi).
- `check_pcb.py`'ye baskı yazısı denetimi eklendi: 94 yazının hiçbiri ped / delik üstünde, parça altında,
  parça çizgisinde, kart kenarında ya da başka bir yazının üstünde olamaz; biri olursa çıktı üretimi durur.
- Bu düzeltmeden önce alınmış Rev C Gerber / PCB dosyaları **kullanılmamalıdır**; geçerli olanlar bu depodaki
  `uretim/` ve `kicad/` klasörleridir.

## Rev B: ürünleştirme denetimi

Kart satılacağı için tasarım, parça veri sayfaları açılıp okunarak ve her değer yeniden hesaplanarak denetlendi.
Denetim `tools/check_design.py` betiğine yazıldı; tasarım her değiştiğinde yeniden çalışır ve bir denetim
başarısız olursa üretim dosyaları çıkmaz. Betik, bilerek bozulan 7 örnek hatayı (kopuk giriş, boşta uç, kısa
devre edilmiş çıkışlar, beslemesiz entegre, düşük gerilimli kondansatör, küçük kılıflı direnç, yanlış geri
besleme direnci) yakaladığı görülerek sınandı.

### Bulunan ve düzeltilen sorunlar

| # | Sorun (Rev A) | Sonucu ne olurdu | Rev B'de |
|---|---|---|---|
| 1 | Şönt parça numarası `CSS2H-2512R-L200F` Bourns kodlamasında **0,2 mΩ** demek (ve böyle bir parça yok) | Yanlış parça gelir; akım 10 kat düşük ölçülür, aşırı akım koruması çalışmaz | Doğru parça `CSS2H-2512K-2L00F` (2 mΩ, %1, 5 W); eşdeğer Vishay `WSLP25122L000FEA` |
| 2 | Bara kondansatörü `EEU-FR1J102` Panasonic kataloğunda **yok** (FR serisi 63 V'ta 820 µF'ta bitiyor) | Sipariş verilemez ya da muadil diye uygunsuz parça takılır | `EEUFS1J102` (FS serisi, 1000 µF / 63 V, 16×25 mm, 2,99 A rms, 105 °C'de 10 000 saat) |
| 3 | Sigorta "20 A ATO" yazıyordu; standart oto sigortaları **32 V DC** anmalıdır, bara 40–59 V | Kısa devrede sigorta arkı söndüremeyebilir (yangın riski) | En az **58 V DC** anmalı sigorta şart; kartta ve BOM'da yazılı. Rev F'de 125 V DC anmalı tüp sigortaya geçildi (bkz. [Rev F](#rev-f-ucuz-sigorta)) |
| 4 | Kumanda klemenslerinde +3,3 V dışarı veriliyordu; START/YÖN/pot girişleri yalnız 1 kΩ ile işlemciye gidiyordu | Sahada 24 V'luk bir kablo yanlış uca değerse işlemci yanar; 3,3 V GND'ye değerse kart kapanır | Giriş başına seri Schottky (D11, D12) + ESD kondansatörü; pot beslemesi diyot + dirençten (D13, R69); pot girişine kıskaç (D14); J8-1 artık GND. Klemensler GND'ye kısa devreye ve +30 V'a dayanır |
| 5 | Bara ölçümü 39k/2k2: TVS darbesinde (77 V) işlemcinin PA0 bacağında 4,13 V (mutlak sınır 4,0 V) | Nadir bir darbede işlemci girişi zarar görebilir | R2 = 2k0 → en kötü durumda 3,78 V |
| 6 | Kondansatörlerin çoğunda gerilim / dielektrik yazmıyordu | Dizgici en ucuzunu (ör. 6,3 V, Y5V) takabilir | BOM'da her kondansatörün anma gerilimi ve tipi var; 56 kondansatörün hepsi ≤ %80 gerilimde |
| 7 | Besleme ve kapı sürüş yolları 0,25 mm | Çalışır ama pay düşük (1 A darbeli kapı akımı, endüktans) | 469 yol parçası 0,5 / 0,4 mm'ye çıkarıldı; güç ağlarında en dar yol 0,5 mm |
| 8 | 3,3 V regülatörü (12 V → 3,3 V, ≈ 0,4 W) yalnız kendi pediyle soğuyordu | 60 °C ortamda jonksiyon ≈ 107 °C (sınır 125 °C) | Soğutma pedine 52 mm² bakır eklendi; hesap yine en kötü değerle (120 °C/W) geçiyor |

LM5017 için düzeltme: anahtarlama frekansı veri sayfasındaki sabitle (9·10⁻¹¹) ≈ 228 kHz'dir (önce 200 kHz
yazılmıştı); bütün sınırlar bu değerle sağlanıyor.

**Sigorta notu:** Rev B–E'de 58 V DC anmalı bıçak sigorta (Littelfuse TAC / FKS) ve kart yuvası kullanılıyordu. Bu parçalar
pahalıydı ve değerleri üretici belgesinden doğrulanamamıştı; Rev F'de bırakıldı (bkz. [Rev F](#rev-f-ucuz-sigorta)).
Lehimli SMD sigortalar incelendi ve seçilmedi: kesme kapasiteleri 300 A ve kondansatör dolma darbesine dayanımları sınırda.

### Riske girmeden yapılan maliyet düşürmeleri

| Değişiklik | Kazanç | Neden risksiz |
|---|---|---|
| Akım ölçüm dirençleri (12 adet) %0,1 → %1 | kart başına ≈ 1 USD | Dirençlerden gelen sıfır noktası kayması (en çok ±1,6 A) yazılımın her açılışta yaptığı sıfırlamayla gider; kazanç hatası ±%2 (şöntün kendisi %1) |
| MOSFET için onaylı ikinci kaynak: TI `CSD19535KCS` (100 V, 3,6 mΩ, Qg 78 nC) | fiyat / tedarik esnekliği | Asıl parçadan (4,5 mΩ, 88 nC) daha iyi değerler, aynı kılıf ve bacak sırası |
| Şönt için ikinci kaynak: Vishay `WSLP25122L000FEA` | tedarik esnekliği | Aynı değer, tolerans ve kılıf; 3 W (30 A tepe akımda 1,8 W) |

Bilerek **yapılmayanlar:** 1 oz bakır (faz yolları ısınır), daha az / daha ucuz bara kondansatörü (dalgalanma
akımı 4 × 2,99 A'in %75'i kadar; pay yok), daha düşük akımlı klemens, SMD sigorta, `IRFB4110` (kapı yükü 2 kat;
ölü zaman ve sürücü ısınması yeniden doğrulanmadan onaylanmaz), `IPP083N10N5` gibi daha ucuz 8 mΩ MOSFET
(ısı ≈ 2 katına çıkar; ancak prototipte sıcaklık ölçüldükten sonra değerlendirilebilir). MOSFET'leri **yalnız
yetkili dağıtıcıdan** alın: aynı adla satılan klon parçalar (ör. farklı marka `IPP045N10N3G`) gerçek değerleri
tutmaz. Asıl maliyet düşüşü adetten gelir (5 adet yerine 100 adet: kart başına yaklaşık yarı fiyat).

## Satıştan önce yapılması gerekenler

Aşağıdakiler masa başında doğrulanamaz; **en az 5 prototip** üzerinde ölçülmeden ürün satılmamalıdır:

1. **Elektriksel doğrulama:** 12 V / 3,3 V hatları, kapı dalga şekilleri ve ölü zaman (osiloskop), faz düğümünde
   gerilim sıçraması (100 V'luk MOSFET'te ≤ 80 V olmalı), **akım ölçümü** (bilinen bir DC akımla her fazın ölçeği:
   beklenen 40,2 mV/A ± %3; op-amp çıkışındaki gürültü; anahtarlama iğnesinin 3 µs'lik körleme içinde söndüğü),
   aşırı akım kesmesinin kalibre edilmiş eşikte (35 ± 1,2 A) çalışması.
2. **Isıl deneme:** tam yükte 1 saat; MOSFET kılıfı, şöntler, sigorta, bara kondansatörleri ve U3 sıcaklıkları
   (soğutucu ve kutu son haliyle). Bara kondansatörü ömrü kılıf sıcaklığına bağlıdır.
3. **Hata denemeleri:** faz–faz kısa devre, motor kilitli, besleme kesilip geri gelmesi, **besleme ters bağlama
   (soğukken ve çalışırken çıkarıp hemen ters takarak)**, kumanda uçlarına 24 V,
   potun kopması, en hızlı duruşta bara geriliminin 52 V'u geçmediği.
4. **EMC ve işaretleme:** Kart tek başına CE işareti taşıyamaz; son ürün (kutu, kablolar, trafo ile birlikte)
   EMC deneyinden geçmelidir. Kartta giriş EMI süzgeci yoktur; deney sonucuna göre besleme girişine ortak mod
   bobini / ferrit ve motor kablosuna ferrit gerekebilir. 40 V, alçak gerilim yönetmeliği sınırının altındadır.
5. **KiCad ERC:** KiCad 7 komut satırında şema ERC'si yok; projeyi açıp *İncele → Elektrik Kuralları Denetimi*'ni
   bir kez çalıştırın (aynı kurallar `check_design.py` içinde ayrıca denetleniyor).
6. **Yazılım:** yukarıdaki "donanımın yazılımdan beklediği ayarlar" tablosu uygulanmış ve denenmiş olmalı.

## Bilinen sınırlamalar

Bunlar tasarım kararıdır; ürünün kullanım yerine göre ek maliyetle giderilebilir (karar sizde):

- **Fren devresi küçük ataletli yük içindir** (Rev G): duruş başına ≈ 56 J, tepe ≈ 610 W, ortalama ≈ 8 W. Volan, büyük
  fan ya da taşıyıcı bant gibi yüklerde yetmez; o durumda daha büyük (dış) bir fren direnci gerekir. Besleme 48 V'u
  aşmamalıdır (trafonun boşta gerilimi dahil): 49 V'un üstünde fren kendiliğinden devrede kalır.
- **Ani akım (inrush) sınırlaması yok:** kart, gerilim altındaki bir kaynağa takılırsa kıvılcım olur. Besleme,
  trafonun primerinden açılıp kapatılıyorsa sorun yoktur.
- **Kartta sigorta yoktur (Rev H).** Besleme hattına 20 A, en az 60 V DC anmalı bir sigorta konmadan kart çalıştırılmamalıdır;
  bunu kullanım kılavuzuna ve ürün etiketine yazın. Sigortasız çalışmada bir MOSFET ya da TVS kısa devre olursa akımı yalnız
  kaynak sınırlar; kart ve kablo yanabilir.
- **Fazdan şaseye/toprağa kısa devre** alt kol şöntlerinden görünmez; bu durumda MOSFET'i sigorta korumaz.
- **Kumanda girişleri yalıtımlı değildir** (GND ortaktır) ve 24 V PNP PLC çıkışıyla doğrudan sürülemez.
- **Güvenli duruş (STO) yoktur**; acil durdurma beslemeyi keserek yapılmalıdır.
- 3,3 V hattından (J5/J6) harici devre beslemeyin: regülatörün ısıl payı ≈ 2 mA'dir.
- Sinyal yolları bu depodaki özel otomatik yönlendirici ile çizildi; elektriksel olarak doğrudur (DRC ve
  bağlantı karşılaştırması temiz) ama elle çizilmiş bir kart kadar derli toplu değildir.
- Sensörsüz sürüş yapısı gereği sıfır hızda konum bilgisi yoktur; ağır yük altında kalkış gereken
  uygulamalarda Hall sensörlü çözüm daha uygundur.

## Doğrulama özeti

| Kontrol | Sonuç |
|---|---|
| Şemadaki tellerin bağlantısı ↔ tasarım tanımı (üretecin kendi denetimi) | 100 ağ, 0 uyumsuzluk |
| KiCad'in şemadan çıkardığı bağlantı listesi ↔ tasarım tanımı | 192 parça, 0 uyumsuzluk |
| PCB ped ağları, kılıf, değer ↔ KiCad'in şemadan çıkardığı liste (`check_pcb.py`) | 192 parça, 512 bacak / 524 ped, 0 uyumsuzluk |
| KiCad tasarım kuralı denetimi (DRC), bitmiş kartta (`check_pcb.py`; ihlal varsa üretim dosyası çıkmaz) | 0 ihlal, 0 bağlanmamış ped |
| Bağlantı kural denetimi: sürülmeyen giriş, çakışan çıkış, kaynaksız besleme, boşta uç (`check_design.py`) | 0 hata |
| Çalışma mantığı ↔ devre: entegre bacak numaraları veri sayfalarıyla, işlemci bacak işlevleri, güç yolu, ters besleme koruması, faz başına 5 işlev zinciri, ölçümler ve girişler (`check_design.py` bölüm 4) | 0 hata; kasıtlı 33 bağlantı hatasının 33'ü yakalandı (`test_check.py`) |
| Klemens / konnektör baskı yazıları ↔ yanlarındaki pedlerin ağı (`check_pcb.py`) | 45 yazı, 0 uyumsuzluk |
| Baskı yazılarının okunurluğu: ped / delik üstünde, parça altında, parça çizgisinde, kart kenarında ya da başka yazının üstünde olmama (`check_pcb.py`) | 103 yazı, 0 hata |
| Akım ölçüm hatları: ölçüm uçları şönt pedlerinin iç kenarında ve ortada, iki hat yan yana (`check_pcb.py`) | 3 faz, 0 hata (bkz. `uretim/denetim_raporu.txt`) |
| Parça zorlanması: 63 kondansatör (gerilim), 68 direnç (güç, gerilim), şöntler | 0 hata |
| Fren devresi: eşik aralığı (besleme ↔ aşırı gerilim kesmesi), fren gücü ve enerjisi, Q8 sıcaklığı (`check_design.py` 3.75) | 0 hata; duruş enerjisi **varsayıma** dayanır |
| Yerleşim: fren direnci ↔ elektrolitik (≥ 10 mm), fren bakırı ↔ ölçüm ağları (≥ 10 mm), 12 V dönüştürücü ↔ ölçüm ağları (≥ 3 mm), parça aralığı (≥ 0,10 mm) (`check_pcb.py`) | 10,7 mm / 18,4 mm / 7,0 mm / 0,19 mm, 0 hata |
| Faz akımı yolları: üst yüzdeki üç faz dolgusunun en dar yeri (`check_pcb.py`) | 8,0 mm şerit, en dar yer 5,6 mm (2,2 mm boyunca); sınır 5 mm |
| Şönt açık devre arızası: işlemci bacağı gerilimi ve akımı, kıskaç diyodu kaçağının ölçüme etkisi (`check_design.py` 3.4) | 0 hata |
| Devre hesapları: LM5017, LDL1117, LM5109B + MOSFET, akım ölçümü, bölücüler, klemens korumaları, TVS, sigorta, ters besleme koruması (Q7 ısısı, 100 V sınırları) | 0 hata |
| KiCad DRC (proje kurallarıyla) | 0 ihlal, 0 bağlanmamış ped |
| Kılıf (courtyard) çakışması (gerçek çevre çizgileriyle) | 0 |

Sonuçların tamamı: `uretim/denetim_raporu.txt`.

## Tasarımı yeniden üretmek

Kart elle çizilmedi; `tools/design.py` içindeki tek bir tanımdan (parçalar, bağlantılar, konumlar) üretilir:

```
tools/build.sh        # hepsi: şema → yerleşim → yönlendirme → dolgu + DRC → denetimler → uretim/
```

`build.sh` kartı baştan yönlendirir; yönlendirici sıraya duyarlı olduğu için yollar her çalıştırmada biraz farklı
çizilebilir (her sonuç aynı DRC'den geçer). Yalnızca şemayı yeniden üretmek için `tools/gen_sch.py`, ardından
çıktılar için `tools/export.sh` yeterlidir; PCB'ye dokunulmaz.

| Betik | Görevi |
|---|---|
| `design.py` | Tek kaynak: her parçanın değeri, kılıfı, pin→ağ eşlemesi ve PCB konumu |
| `gen_sch.py` | KiCad şemasını çizer (sayfa düzeni buradadır) ve bağlantıları `design.py` ile, ardından KiCad'in kendi bağlantı listesiyle karşılaştırır |
| `gen_pcb.py` | Parçaları yerleştirir, güç bakırlarını (giriş, VBUS, faz, şönt, GND düzlemi) çizer |
| `router.py` | Sinyal yollarını çizer (0,25 mm ızgarada A*, sök-yeniden-çiz); şöntlerin ölçüm hatlarını önce ve çift olarak (yan yana) çizer |
| `finish_pcb.py` | Besleme / kapı yollarını kalınlaştırma, GND dolguları, serigrafi, PCB'yi şemaya bağlama (ağ adları, sayfa yolları), dolgu hesaplama ve DRC |
| `check_design.py` | Elektriksel tasarım denetimi: bağlantı kuralları, parça zorlanmaları, devre hesapları, çalışma mantığı ↔ devre uyumu (bacak numaraları veri sayfalarıyla, her işlev zinciri bağlantı listesinde) → `uretim/denetim_raporu.txt` |
| `test_check.py` | Denetimin denetimi: tasarıma (yalnız bellekte) 33 bağlantı hatası verir, `check_design.py` hepsini yakalamalıdır |
| `check_pcb.py` | Bitmiş PCB'yi şemayla ped ped karşılaştırır (ağ, kılıf, değer), klemens baskı yazılarını yanlarındaki pedlerle karşılaştırır, her baskı yazısının dizilmiş kartta okunur olduğunu denetler, şöntlerin ölçüm uçlarının pedlerin iç kenarından alındığını ve iki hattın yan yana gittiğini denetler, en dar yolları raporlar |
| `kelvin_resmi.py` | Bir ya da birkaç kartta şöntlerin ölçüm hatlarını çizer (`dokuman/akim_olcum_hatlari.png`) |
| `gorunum3b/` | 3 boyutlu görünüm: `sahne.py` (parça modelleri + kart dokuları → tek HTML), `goruntuleyici.js` (kitaplıksız WebGL görüntüleyici), `cek.js` (PNG görüntüler), `uret.sh` |
| `gen_bom.py`, `export.sh` | BOM, Gerber, delik, PDF ve PNG çıktıları; denetimlerden biri başarısızsa durur |

Gereksinim: KiCad 7 (`kicad-cli` ve `pcbnew` Python modülü), numpy, poppler-utils, zip.
Bir değer ya da konum değiştirmek için `design.py` düzenlenip `build.sh` yeniden çalıştırılır; küçük
düzeltmeler doğrudan KiCad'de de yapılabilir (o durumda betikleri yeniden çalıştırmak el ile yapılan
değişikliği siler).
