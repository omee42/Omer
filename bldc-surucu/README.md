# 500 W Sensörsüz BLDC Motor Sürücü Kartı — 40 VDC, 3 Faz (Rev C)

40 VDC ile beslenen, 500 W sınıfı 3 fazlı fırçasız DC motoru **sensörsüz** (Hall'süz) süren,
hızı **potansiyometre** ile ayarlanan sürücü kartının KiCad şeması, 4 katlı PCB'si ve üretim dosyaları.

![Kartın dizilmiş hali (3B çizim)](dokuman/3b_gorunum/3b_genel.png)

Üstteki görüntü kartın dizilmiş halinin 3 boyutlu çizimidir; başka açılar ve fareyle / parmakla döndürülebilen
görüntüleyici için bkz. [3 boyutlu görünüm](#3-boyutlu-görünüm). Bakır ve serigrafi çizimi:
`uretim/resimler/1_ust_bakir_serigrafi.png`.

> **Durum:** Rev C — Rev B'ye **ters besleme koruması (ideal diyot)** eklendi (bkz.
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
| Akım ölçümü | Her fazın alt kolunda 2 mΩ / 5 W şönt, Kelvin bağlantı, kazanç 20,1, ±39 A tam skala |
| Konum algılama | BEMF bölücüleri (39k / 2k2) + 3 şönt → sensörsüz FOC veya 6 adım |
| Kumanda girişleri | Kuru kontak / NPN (GND'ye çekince aktif); klemensler **GND'ye kısa devreye ve yanlışlıkla verilen +30 V'a dayanır** |
| Hız ayarı | 10 kΩ pot (J7) → ADC; ayrıca START ve YÖN girişleri (J8), kart üstü START/STOP butonu |
| Korumalar | **ters besleme koruması** (ideal diyot: IPT015N10N5 + LM5050-1), 20 A bıçak sigorta (**en az 58 V DC tip**), SMCJ48A TVS, donanımsal aşırı akım (karşılaştırıcı → PWM kesme), bara gerilimi ve NTC sıcaklık ölçümü, UVLO ≈ 20 V |
| İç beslemeler | 40 V → 12 V (LM5017 senkron buck, ~200 kHz) → 3,3 V (LDL1117) |
| DC bara | 4 × 1000 µF / 63 V + her yarım köprüde 2,2 µF + 100 nF / 100 V seramik |
| PCB | 162 × 67,5 mm, 4 kat, tüm parçalar üst yüzde, 4 × M3 montaj deliği |
| Arayüz | SWD (J6), UART 3,3 V (J5), 3 durum LED'i |

## Şema nasıl okunur

Şema 7 sayfadır (`uretim/sema.pdf`; KiCad'de `kicad/bldc_surucu_500w.kicad_pro`):

| Sayfa | İçerik |
|---|---|
| 1 · Genel bakış | Blok şema: hangi sayfa ne yapar, aralarında hangi sinyaller gider |
| 2 · Güç | 40 V giriş, sigorta, TVS, bara kondansatörleri, 12 V düşürücü, 3,3 V regülatör |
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
kicad/     KiCad 7 projesi: şema (7 sayfa, .kicad_sch), PCB (.kicad_pcb), proje/kurallar (.kicad_pro)
uretim/    Üretim ve dokümantasyon çıktıları
  sema.pdf                     şema (7 sayfa A4; sayfa sayfa PNG önizlemeleri resimler/sema-1..7.png)
  pcb_katmanlar.pdf            7 sayfa: üst bakır, iç kat 1 (GND), iç kat 2, alt bakır, montaj, serigrafiler
  bldc_surucu_500w_gerber.zip  Gerber + Excellon delik dosyaları (PCB üreticisine bu gönderilir)
  gerber/                      aynı dosyaların açık hali
  malzeme_listesi.csv          BOM (70 kalem, 171 parça; her kondansatörün anma gerilimi ve tipi yazılı)
  denetim_raporu.txt           elektriksel tasarım denetiminin sonuçları (her üretimde yeniden hesaplanır)
  dizgi_konumlari.csv          dizgi (pick-and-place) koordinatları
  resimler/                    PNG önizlemeler
dokuman/   calisma_mantigi.docx: kartın çalışma mantığı (Word); blok şeması ve belgeyi üreten betikler
  3b_gorunum/                  kartın 3 boyutlu görünümü: kart_3b.html (döndürülebilir) ve 8 PNG görüntü
tools/     Tasarımı üreten betikler (aşağıda)
```

## Devre nasıl çalışır

Ayrıntılı anlatım (komütasyon, kalkış, korumalar, duruş, çalışma sırası): [`dokuman/calisma_mantigi.docx`](dokuman/calisma_mantigi.docx).

1. **Güç girişi (J1 → F1 → Q7 → VBUS):** 40 V, sigortadan ve ideal diyot MOSFET'inden (Q7) geçip alt bakır
   yüzeydeki geniş VBUS dolgusuna girer. Doğru bağlantıda U7 (LM5050-1) Q7'yi tam iletimde tutar (1,5 mΩ);
   **+ ve − ters bağlanırsa Q7 kapalı kalır, karta akım girmez, sigorta atmaz ve hiçbir parça zarar görmez.**
   TVS (D1) 53 V üstündeki darbeleri kırpar. Dönüş akımı iç kattaki kesintisiz GND düzleminden akar.
2. **Yarım köprüler:** Her faz için bir üst (VBUS → faz) ve bir alt (faz → şönt → GND) MOSFET. LM5109B,
   MCU'nun 3,3 V PWM sinyallerini 12 V kapı sürüşüne çevirir; üst MOSFET'in kapı gerilimi bootstrap
   (4R7 + ES1D + 1 µF) ile üretilir. Sürücü girişlerindeki 10 kΩ dirençler MCU resetteyken köprüyü kapalı tutar.
   **Ölü zaman (dead-time) yazılımda TIM1 ile verilir** — LM5109B'de çapraz iletim kilidi yoktur.
3. **Akım ölçümü:** Şönt gerilimi Kelvin uçlarından (NT1–NT6) alınır, MCU'nun dahili op-amp'ları ile
   20,1 kat yükseltilir ve 1,65 V ofsetlenir. Aynı sinyal dahili karşılaştırıcılara gider; aşırı akımda
   PWM donanımsal olarak kesilir.
4. **Sensörsüz konum:** Faz gerilimleri 39k/2k2 bölücülerle ADC'ye gelir (BAT54S ile 0–3,3 V'a kenetli).
5. **Hız ayarı:** Pot gerilimi PB12'den okunur, yazılım bunu hız referansına çevirir. Pot beslemesi bir diyot
   ve dirençten geçtiği için pot üst ucu ≈ 3,0 V'tur (yazılım tam hızı 2,7 V'ta kabul etmelidir).
6. **Kumanda girişleri:** START ve YÖN klemensleri seri Schottky diyotla işlemciden ayrılmıştır; kontak GND'ye
   çekince giriş 0 olur, klemense yanlışlıkla +24 V verilirse diyot keser ve karta akım girmez.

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
  şeritlerden geçer: 1 oz ile 15 A'de yaklaşık 20 °C, 2 oz ile yaklaşık 10 °C ısınır. Giriş akımı sigortadan
  Q7'ye alt yüzdeki 5 mm'lik bakırdan ve 10 geçiş deliğinden (via) gider; bu yol da 2 oz'a göre hesaplandı.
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
| ![Güç girişi: J1, F1, Q7, U7](dokuman/3b_gorunum/3b_guc_girisi.png) | ![Sürücü katı](dokuman/3b_gorunum/3b_surucu_kati.png) |

Neyin birebir, neyin yaklaşık olduğu:

- **Birebir:** kart ölçüsü ve delikler, her parçanın yeri ve yönü, pedler, yollar, bakır alanlar, lehim maskesi
  açıklıkları ve serigrafi — hepsi üretim dosyalarını (Gerber) üreten aynı KiCad dosyasından çizilir.
- **Kılıf ölçüsünde doğru, ayrıntıda genel:** parça gövdeleri KiCad'in 3B kitaplığındaki (CC BY-SA 4.0) kılıf
  modelleridir; üzerlerinde üretici yazısı / parça kodu yoktur, renkleri seçilen markaya göre değişebilir
  (ör. elektrolitik kondansatör, klemens).
- **Elle çizilen:** F1 sigorta yuvası ve takılı 20 A sigorta (kitaplıkta modeli yok; ayak izi ve standart ATO
  ölçülerinden kutu olarak çizildi). U2 için, açık pedi olmayan aynı gövdeli SOIC-8 modeli kullanıldı.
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
| Aşırı akım (karşılaştırıcı → TIM1 break) | ≤ 35 A | ölçüm tam skalası ±39 A |
| Aşırı gerilim: PWM'i kes | 52 V | TVS 53,3 V'ta iletime geçer; sürekli iletimde yanar |
| Düşük gerilim: çalışma | < 22 V | 12 V regülatörü 18–20 V'ta kapanır |
| Bara gerilimi ölçeği | 39k / 2k0 → 3,3 V = 67,6 V | (BEMF bölücüleri 39k / 2k2) |
| Akım ölçeği | 2 mΩ × 20,1 = 40,2 mV/A, sıfır = 1,65 V | sıfır noktası her çalıştırmada ölçülüp düşülmeli (dirençler %1) |
| Pot tam skala | 2,7 V | pot üst ucu ≈ 3,0 V |
| Duruş | serbest duruş + akım sınırlı kısa devre freni | fren direnci yok; kondansatörler yalnız ≈ 2 J enerji alabilir |
| Aşırı sıcaklık | NTC_ADC > 2,4 V (≈ 80 °C) uyarı, > 2,7 V (≈ 100 °C) dur | NTC MOSFET sırasının yanında |
| START girişi | seviye olarak okunur: 0 = kontak kapalı = çalış | kablo kopunca motor durur; kart üstü buton aynı girişe paralel, basılı tutulurken çalıştırır |
| PB4 (UART RX) | açılışta `UCPD1_DBDIS` kurulmalı, iç yukarı çekme açılmalı | PA10 (PWM) yüksekken işlemcinin içindeki 5,1 kΩ direnç PB4'ü GND'ye çeker (DS12589 not 6) |
| PC13 (TIM1_CH1N) | çıkış hızı “düşük” | bacak en çok 3 mA verir (DS12589 not 2); devrede 0,36 mA çekiliyor |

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
| 3 | Sigorta "20 A ATO" yazıyordu; standart oto sigortaları **32 V DC** anmalıdır, bara 40–59 V | Kısa devrede sigorta arkı söndüremeyebilir (yangın riski) | En az **58 V DC** anmalı bıçak sigorta şart; kartta ve BOM'da yazılı. Bkz. aşağıdaki not |
| 4 | Kumanda klemenslerinde +3,3 V dışarı veriliyordu; START/YÖN/pot girişleri yalnız 1 kΩ ile işlemciye gidiyordu | Sahada 24 V'luk bir kablo yanlış uca değerse işlemci yanar; 3,3 V GND'ye değerse kart kapanır | Giriş başına seri Schottky (D11, D12) + ESD kondansatörü; pot beslemesi diyot + dirençten (D13, R69); pot girişine kıskaç (D14); J8-1 artık GND. Klemensler GND'ye kısa devreye ve +30 V'a dayanır |
| 5 | Bara ölçümü 39k/2k2: TVS darbesinde (77 V) işlemcinin PA0 bacağında 4,13 V (mutlak sınır 4,0 V) | Nadir bir darbede işlemci girişi zarar görebilir | R2 = 2k0 → en kötü durumda 3,78 V |
| 6 | Kondansatörlerin çoğunda gerilim / dielektrik yazmıyordu | Dizgici en ucuzunu (ör. 6,3 V, Y5V) takabilir | BOM'da her kondansatörün anma gerilimi ve tipi var; 56 kondansatörün hepsi ≤ %80 gerilimde |
| 7 | Besleme ve kapı sürüş yolları 0,25 mm | Çalışır ama pay düşük (1 A darbeli kapı akımı, endüktans) | 469 yol parçası 0,5 / 0,4 mm'ye çıkarıldı; güç ağlarında en dar yol 0,5 mm |
| 8 | 3,3 V regülatörü (12 V → 3,3 V, ≈ 0,4 W) yalnız kendi pediyle soğuyordu | 60 °C ortamda jonksiyon ≈ 107 °C (sınır 125 °C) | Soğutma pedine 52 mm² bakır eklendi; hesap yine en kötü değerle (120 °C/W) geçiyor |

LM5017 için düzeltme: anahtarlama frekansı veri sayfasındaki sabitle (9·10⁻¹¹) ≈ 228 kHz'dir (önce 200 kHz
yazılmıştı); bütün sınırlar bu değerle sağlanıyor.

**Sigorta notu (satın almada dikkat):** 58 V DC ve üstü anmalı, standart boy (ATO) bıçak sigorta olarak
Littelfuse *TAC ATO 58 V* (`142.6185.5202`) ve *FKS 80 V* (`166.7000.5202`) serileri var; FKS serisi için üretici
2026'da üretimden kaldırma bildirimi yayımladı. Bu iki parça numarasını ve yuvanın (`178.6165.0001`) güncel
gerilim anmasını üretici sitesinden doğrulayamadım (site otomatik erişimi reddediyor) — **siparişten önce
dağıtıcıdan "58 V DC anmalı ATO boy sigorta" olarak teyit edin.** Lehimli SMD sigortalar incelendi ve
seçilmedi: kesme kapasiteleri 300 A (bıçak sigortada 1000 A) ve kondansatör dolma darbesine dayanımları sınırda.

### Riske girmeden yapılan maliyet düşürmeleri

| Değişiklik | Kazanç | Neden risksiz |
|---|---|---|
| Akım ölçüm dirençleri (12 adet) %0,1 → %1 | kart başına ≈ 1 USD | Sıfır noktası kayması (en çok ±1,6 A) yazılımın her açılışta yaptığı sıfırlamayla gider; kazanç hatası ±%2 (şöntün kendisi %1) |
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
   gerilim sıçraması (100 V'luk MOSFET'te ≤ 80 V olmalı), akım ölçüm ölçeği, aşırı akım kesmesinin çalışması.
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

- **Fren direnci (chopper) yok.** Motor hızlı yavaşlatılırsa enerji baraya döner; trafolu besleme bu enerjiyi
  geri alamaz, kondansatörler ≈ 2 J alabilir. Yazılım serbest duruş + akım sınırlı fren kullanmalıdır. Büyük
  ataletli yük hızlı durdurulacaksa fren direnci çıkışı (1 MOSFET + güç direnci, ≈ 3–4 USD) gerekir.
- **Ani akım (inrush) sınırlaması yok:** kart, gerilim altındaki bir kaynağa takılırsa kıvılcım olur. Besleme,
  trafonun primerinden açılıp kapatılıyorsa sorun yoktur.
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
| Şemadaki tellerin bağlantısı ↔ tasarım tanımı (üretecin kendi denetimi) | 91 ağ, 0 uyumsuzluk |
| KiCad'in şemadan çıkardığı bağlantı listesi ↔ tasarım tanımı | 437 pin, 0 uyumsuzluk |
| PCB ped ağları, kılıf, değer ↔ KiCad'in şemadan çıkardığı liste (`check_pcb.py`) | 171 parça, 455 pin / 467 ped, 0 uyumsuzluk |
| Bağlantı kural denetimi: sürülmeyen giriş, çakışan çıkış, kaynaksız besleme, boşta uç (`check_design.py`) | 0 hata |
| Çalışma mantığı ↔ devre: entegre bacak numaraları veri sayfalarıyla, işlemci bacak işlevleri, güç yolu, ters besleme koruması, faz başına 5 işlev zinciri, ölçümler ve girişler (`check_design.py` bölüm 4) | 0 hata; kasıtlı 24 bağlantı hatasının 24'ü yakalandı (`test_check.py`) |
| Klemens / konnektör baskı yazıları ↔ yanlarındaki pedlerin ağı (`check_pcb.py`) | 45 yazı, 0 uyumsuzluk |
| Baskı yazılarının okunurluğu: ped / delik üstünde, parça altında, parça çizgisinde, kart kenarında ya da başka yazının üstünde olmama (`check_pcb.py`) | 94 yazı, 0 hata |
| Parça zorlanması: 58 kondansatör (gerilim), 59 direnç (güç, gerilim), şöntler | 0 hata |
| Devre hesapları: LM5017, LDL1117, LM5109B + MOSFET, akım ölçümü, bölücüler, klemens korumaları, TVS, sigorta, ters besleme koruması (Q7 ısısı, 100 V sınırları) | 0 hata, 1 uyarı (36 V'ta sigorta yükü %82) |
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
| `router.py` | Sinyal yollarını çizer (0,25 mm ızgarada A*, sök-yeniden-çiz) |
| `finish_pcb.py` | Besleme / kapı yollarını kalınlaştırma, GND dolguları, serigrafi, PCB'yi şemaya bağlama (ağ adları, sayfa yolları), dolgu hesaplama ve DRC |
| `check_design.py` | Elektriksel tasarım denetimi: bağlantı kuralları, parça zorlanmaları, devre hesapları, çalışma mantığı ↔ devre uyumu (bacak numaraları veri sayfalarıyla, her işlev zinciri bağlantı listesinde) → `uretim/denetim_raporu.txt` |
| `test_check.py` | Denetimin denetimi: tasarıma (yalnız bellekte) 24 bağlantı hatası verir, `check_design.py` hepsini yakalamalıdır |
| `check_pcb.py` | Bitmiş PCB'yi şemayla ped ped karşılaştırır (ağ, kılıf, değer), klemens baskı yazılarını yanlarındaki pedlerle karşılaştırır, her baskı yazısının dizilmiş kartta okunur olduğunu denetler, en dar yolları raporlar |
| `gorunum3b/` | 3 boyutlu görünüm: `sahne.py` (parça modelleri + kart dokuları → tek HTML), `goruntuleyici.js` (kitaplıksız WebGL görüntüleyici), `cek.js` (PNG görüntüler), `uret.sh` |
| `gen_bom.py`, `export.sh` | BOM, Gerber, delik, PDF ve PNG çıktıları; denetimlerden biri başarısızsa durur |

Gereksinim: KiCad 7 (`kicad-cli` ve `pcbnew` Python modülü), numpy, poppler-utils, zip.
Bir değer ya da konum değiştirmek için `design.py` düzenlenip `build.sh` yeniden çalıştırılır; küçük
düzeltmeler doğrudan KiCad'de de yapılabilir (o durumda betikleri yeniden çalıştırmak el ile yapılan
değişikliği siler).
