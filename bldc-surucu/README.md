# 500 W Sensörsüz BLDC Motor Sürücü Kartı — 40 VDC, 3 Faz (Rev A)

40 VDC ile beslenen, 500 W sınıfı 3 fazlı fırçasız DC motoru **sensörsüz** (Hall'süz) süren,
hızı **potansiyometre** ile ayarlanan sürücü kartının KiCad şeması, 4 katlı PCB'si ve üretim dosyaları.

![Kartın üst yüzü](uretim/resimler/1_ust_bakir_serigrafi.png)

> **Durum:** Rev A prototip tasarımı. Şema–PCB bağlantı listesi ve tasarım kuralları (DRC) yazılımla
> doğrulandı; kart henüz **üretilip denenmedi** ve **yazılımı (firmware) bu teslimatta yok** — bkz.
> [Bilinen sınırlamalar](#bilinen-sınırlamalar-ve-üretmeden-önce-kontrol-edilecekler).

## Teknik özellikler

| | |
|---|---|
| Besleme | 40 VDC nominal (çalışma 20–55 V), karta doğrultulmuş/filtrelenmiş DC girer |
| Motor | 3 faz BLDC/PMSM, sensörsüz (yalnızca 3 faz ucu) |
| Güç | 500 W sürekli; faz akımı 15 A sürekli, 30 A tepe (soğutuculu) |
| Güç katı | 6 × IPP045N10N3 G (100 V, 4,5 mΩ, TO-220), 3 × LM5109B yarım köprü sürücü |
| Kontrolcü | STM32G431RBT6 (dahili 3 op-amp + karşılaştırıcı), pin dizilimi ST **B-G431B-ESC1** ile aynı |
| Akım ölçümü | Her fazın alt kolunda 2 mΩ / 3 W şönt, Kelvin bağlantı, kazanç 20,1, ±41 A tam skala |
| Konum algılama | BEMF bölücüleri (39k / 2k2) + 3 şönt → sensörsüz FOC veya 6 adım |
| Hız ayarı | 10 kΩ pot (J7) → ADC; ayrıca START ve YÖN girişleri (J8), kart üstü START/STOP butonu |
| Korumalar | 20 A ATO sigorta, SMCJ48A TVS, donanımsal aşırı akım (karşılaştırıcı → PWM kesme), bara gerilimi ve NTC sıcaklık ölçümü, UVLO ≈ 20 V |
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
  malzeme_listesi.csv          BOM (60 kalem, 156 parça)
  dizgi_konumlari.csv          dizgi (pick-and-place) koordinatları
  resimler/                    PNG önizlemeler
tools/     Tasarımı üreten betikler (aşağıda)
```

## Devre nasıl çalışır

1. **Güç girişi (J1 → F1 → VBUS):** 40 V, sigortadan geçip alt bakır yüzeydeki geniş VBUS dolgusuna girer.
   TVS (D1) 53 V üstündeki darbeleri kırpar. Dönüş akımı iç kattaki kesintisiz GND düzleminden akar.
2. **Yarım köprüler:** Her faz için bir üst (VBUS → faz) ve bir alt (faz → şönt → GND) MOSFET. LM5109B,
   MCU'nun 3,3 V PWM sinyallerini 12 V kapı sürüşüne çevirir; üst MOSFET'in kapı gerilimi bootstrap
   (4R7 + ES1D + 1 µF) ile üretilir. Sürücü girişlerindeki 10 kΩ dirençler MCU resetteyken köprüyü kapalı tutar.
   **Ölü zaman (dead-time) yazılımda TIM1 ile verilir** — LM5109B'de çapraz iletim kilidi yoktur.
3. **Akım ölçümü:** Şönt gerilimi Kelvin uçlarından (NT1–NT6) alınır, MCU'nun dahili op-amp'ları ile
   20,1 kat yükseltilir ve 1,65 V ofsetlenir. Aynı sinyal dahili karşılaştırıcılara gider; aşırı akımda
   PWM donanımsal olarak kesilir.
4. **Sensörsüz konum:** Faz gerilimleri 39k/2k2 bölücülerle ADC'ye gelir (BAT54S ile 0–3,3 V'a kenetli).
5. **Hız ayarı:** Pot gerilimi PB12'den okunur, yazılım bunu hız referansına çevirir.

## Bağlantılar

| Konnektör | Uçlar |
|---|---|
| **J1** güç girişi | sol kutup **+40 V**, sağ kutup **GND** (kartta yazılı) |
| **J2 / J3 / J4** motor | U / V / W — her klemensin iki kutbu da aynı fazdır (kalın kablo veya çift kablo için) |
| **J7** pot (10 kΩ lineer) | 1: 3V3 · 2: orta uç · 3: GND |
| **J8** kumanda | 1: 3V3 · 2: START · 3: YÖN · 4: GND — START ve YÖN, GND'ye kısa devre edilince aktif (kuru kontak / NPN) |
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
  şeritlerden geçer: 1 oz ile 15 A'de yaklaşık 20 °C, 2 oz ile yaklaşık 10 °C ısınır.
- En küçük yol / aralık 0,25 / 0,2 mm, en küçük via 0,6 mm ped / 0,3 mm delik — standart üretim sınırları içinde.
- Üreticiye `uretim/bldc_surucu_500w_gerber.zip` dosyasını gönderin.

## Montaj notları

- **Soğutucu şart.** MOSFET'ler kartın alt kenarında dik durur, metal sırtları kenara bakar; hepsi tek bir
  alüminyum çubuğa/soğutucuya vidalanır. Tam yükte MOSFET başına 2–3 W, toplam ≈ 15 W ısı çıkar.
- **MOSFET sırtları elektriksel olarak canlıdır** (üst MOSFET'lerde +40 V, alt MOSFET'lerde faz gerilimi).
  Her MOSFET ile soğutucu arasına **izolasyon pedi + izoleli vida pulu** koyun; yoksa kısa devre olur.
- MOSFET'leri önce soğutucuya vidalayıp sonra lehimleyin; böylece bacaklar gerilmez.
- NT1–NT6 "net-tie" parça değildir, lehimlenecek bir şey yoktur (şöntün Kelvin ölçüm uçlarıdır).
- C1–C4 elektrolitiklerde kutup: **+ uç klemens tarafında** (serigrafide + işareti).
- Küçük dirençlerin/kondansatörlerin referansları serigrafide yoktur; `pcb_katmanlar.pdf` 5. sayfadaki
  montaj çizimini ve `dizgi_konumlari.csv` dosyasını kullanın.

## İlk çalıştırma (yazılım yüklemeden önce)

1. MOSFET'leri takmadan önce kartı **akım sınırlı (≈ 100 mA) ayarlı kaynaktan** 24–40 V ile besleyin.
2. +12 V (C12 üstünde) ve +3,3 V (yeşil LED yanar) gerilimlerini ölçün.
3. ST-LINK ile J6'dan MCU'ya bağlanılabildiğini doğrulayın.
4. Ancak bundan sonra güç katını ve motoru bağlayın; ilk denemeleri akım sınırlı kaynakla ve düşük hızda yapın.

## Yazılım (sonraki adım)

Kartın pin dizilimi ST'nin B-G431B-ESC1 referans kartıyla aynı seçildi; bu sayede ST Motor Control
Workbench (MCSDK) sensörsüz FOC projesi küçük parametre değişiklikleriyle (şönt 2 mΩ, kazanç 20,1,
bara bölücü 39k/2k2, ölü zaman ≈ 300 ns, PWM 20 kHz) kullanılabilir. Pot → hız referansı, START/YÖN
girişleri ve hata LED'i için uygulama kodu ayrıca yazılacak. **Firmware bu teslimata dahil değildir.**

## Bilinen sınırlamalar ve üretmeden önce kontrol edilecekler

- **Bu bir Rev A prototiptir; üretilip test edilmedi.** Sipariş vermeden önce güç elektroniği bilen bir
  mühendisin şemayı ve yerleşimi gözden geçirmesini öneririm. İlk seferde 5 adet prototip yaptırın.
- Sinyal yolları bu depodaki özel otomatik yönlendirici ile çizildi; elektriksel olarak doğrudur ama elle
  çizilmiş bir kart kadar derli toplu değildir. Kapı sürüş ve 12 V yolları 0,25 mm genişliktedir (ortalama
  akımları için yeterli; istenirse KiCad'de kalınlaştırılabilir).
- LM5017 çevresindeki değerler (Ron, geri besleme, dalgalanma enjeksiyonu) veri sayfası formülleriyle
  hesaplandı, benzetim/ölçümle doğrulanmadı — TI WEBENCH ile karşılaştırın.
- **Ters kutup koruması yok** (ters bağlanırsa TVS/gövde diyotları iletir ve sigorta atar). **Ani akım
  (inrush) sınırlaması yok:** 4000 µF boş kondansatöre gerilim verilirken kıvılcım olur; besleme tarafında
  NTC veya yumuşak kalkış önerilir.
- **Fren direnci (chopper) yok.** Motor hızlı yavaşlatılırsa bara gerilimi yükselir; yazılım bara
  gerilimini izleyip frenlemeyi sınırlamalıdır (kondansatörler 63 V).
- Sensörsüz sürüş yapısı gereği sıfır hızda konum bilgisi yoktur; ağır yük altında kalkış gereken
  uygulamalarda Hall sensörlü çözüm daha uygundur.
- 40 V "güvenli çok düşük gerilim" sınırındadır ama 500 W'lık bir kaynak kısa devrede tehlikeli akım verir;
  sigortasız çalıştırmayın.

## Doğrulama özeti

| Kontrol | Sonuç |
|---|---|
| Şemadaki tellerin bağlantısı ↔ tasarım tanımı (üretecin kendi denetimi) | 83 ağ, 0 uyumsuzluk |
| KiCad'in şemadan çıkardığı bağlantı listesi ↔ tasarım tanımı | 401 pin, 0 uyumsuzluk |
| PCB ped ağları ↔ KiCad'in şemadan çıkardığı bağlantı listesi (ağ adları dahil) | 419 pin / 431 ped, 0 uyumsuzluk |
| KiCad DRC (proje kurallarıyla) | 0 ihlal, 0 bağlanmamış ped |
| Kılıf (courtyard) çakışması | 0 |

KiCad 7'nin komut satırında şema ERC'si olmadığı için ERC çalıştırılmadı; projeyi KiCad'de açınca
*İncele → Elektrik Kuralları Denetimi* ile bir kez çalıştırmanız iyi olur.

## Tasarımı yeniden üretmek

Kart elle çizilmedi; `tools/design.py` içindeki tek bir tanımdan (parçalar, bağlantılar, konumlar) üretilir:

```
tools/build.sh        # hepsi: şema → yerleşim → yönlendirme → dolgu + DRC → uretim/
```

`build.sh` kartı baştan yönlendirir; yönlendirici sıraya duyarlı olduğu için yollar her çalıştırmada biraz farklı
çizilebilir (her sonuç aynı DRC'den geçer). Yalnızca şemayı yeniden üretmek için `tools/gen_sch.py`, ardından
çıktılar için `tools/export.sh` yeterlidir; PCB'ye dokunulmaz.

| Betik | Görevi |
|---|---|
| `design.py` | Tek kaynak: her parçanın değeri, kılıfı, pin→ağ eşlemesi ve PCB konumu |
| `gen_sch.py` | KiCad şemasını çizer (sayfa düzeni buradadır) ve bağlantıları `design.py` ile, ardından KiCad'in kendi bağlantı listesiyle karşılaştırır |
| `gen_pcb.py` | Parçaları yerleştirir, güç bakırlarını (VBUS, faz, şönt, GND düzlemi) çizer |
| `router.py` | Sinyal yollarını çizer (0,25 mm ızgarada A*, sök-yeniden-çiz) |
| `finish_pcb.py` | GND dolguları, serigrafi, PCB'yi şemaya bağlama (ağ adları, sayfa yolları), dolgu hesaplama ve DRC |
| `gen_bom.py`, `export.sh` | BOM, Gerber, delik, PDF ve PNG çıktıları |

Gereksinim: KiCad 7 (`kicad-cli` ve `pcbnew` Python modülü), numpy, poppler-utils, zip.
Bir değer ya da konum değiştirmek için `design.py` düzenlenip `build.sh` yeniden çalıştırılır; küçük
düzeltmeler doğrudan KiCad'de de yapılabilir (o durumda betikleri yeniden çalıştırmak el ile yapılan
değişikliği siler).
