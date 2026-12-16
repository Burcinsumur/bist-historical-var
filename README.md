# BIST Historical VaR — Yıldız Pazar + Ana Pazar

Borsa İstanbul Yıldız Pazar (149) ve Ana Pazar (396) paylarının tamamı için, hisse bazında ve portföy düzeyinde
**1 günlük, %99,9 güven seviyeli, 252 günlük tarihsel simülasyon VaR** hesaplayan, Excel raporu üreten,
e-postayla gönderen ve **GitHub Actions** üzerinde her iş günü otomatik çalışan bir risk raporlama aracı.

> **English summary:** End-to-end historical-simulation Value-at-Risk engine for the ~545 stocks on Borsa Istanbul's
> Star and Main markets. It pulls adjusted daily closes from Yahoo Finance, cleans unadjusted corporate actions,
> computes 1-day 99.9% VaR / ES per stock and for an equally weighted (1 TRY each) portfolio, writes an auditable
> Excel report (with in-sheet formula checks), emails it, and runs every business day on GitHub Actions (Google Cloud Run deployment also included).

## Örnek sonuç — 09.12.2026

Portföy: 252 günlük geçmişi tam olan **508 hisse × 1 TL = 508 TL**
([examples/BIST_VaR_20261209.xlsx](examples/BIST_VaR_20261209.xlsx))

| Ölçü (1 gün, %99,9) | TL | Nominale oranı |
|---|---:|---:|
| Portföy VaR (ampirik) | 31,71 | %6,24 |
| Portföy VaR (interpolasyonlu) | 30,74 | %6,05 |
| Hisse VaR'ları toplamı (çeşitlendirmesiz) | 47,01 | %9,25 |
| Çeşitlendirme etkisi | 15,30 | — |
| Yıldız Pazar alt portföyü (147 hisse) | 8,70 | %5,92 |
| Ana Pazar alt portföyü (361 hisse) | 23,01 | %6,37 |

Gözlemler:
- Portföyün en kötü günü 21.05.2026 oldu (−31,71 TL). Pek çok hissenin en kötü günü de bu tarih.
- Çok sayıda Ana Pazar hissesinin VaR'ı tam 0,10 TL çıkıyor. Bu hisseler son bir yılda en az bir kez taban oldu.
  %99,9 VaR'ı burada BIST'in %10 fiyat marjı sınırlıyor.
- Ham Yahoo verisinde 16 hissede ±%10 marjını aşan sıçrama vardı (düzeltilmemiş bölünme/sermaye artırımı;
  örneğin tek günde −%93). Temizlenmeseydi bu hisselerin VaR'ı 1 TL'ye yaklaşırdı.

## Metodoloji

| Adım | Uygulama |
|---|---|
| Evren | KAP Pazarlar sayfasından güncel Yıldız + Ana Pazar listesi. Yedek: `data/tickers.csv` (01.10.2026 dağılımı) |
| Fiyat | Yahoo Finance `KOD.IS`, bedelsiz ve temettü düzeltilmiş kapanış |
| Takvim | Hisselerin en az yarısında fiyat olan günler. Eksik tekil fiyatlar en fazla 5 gün ileri taşınır. Yayımlanmamış kapanışlar ve süren seans böylece elenir |
| Veri temizliği | \|getiri\| > %10,5 (BIST fiyat marjı %10) olan günler düzeltilmemiş kurumsal işlem sayılır ve 0 alınır. Hepsi raporda listelenir |
| Getiri | Son 252 günlük basit getiri, 1 TL nominal × getiri = günlük K/Z |
| VaR | Ampirik: ⌈252 × 0,001⌉ = 1 → en kötü günlük kayıp (ana ölçü). Interpolasyonlu: Excel `PERCENTILE(…;0,001)` ile birebir aynı |
| ES | Kuyruktaki gözlemlerin ortalaması (252 gözlemde ampirik VaR'a eşit) |
| Endeksler | XU030, XU050 ve XU100 aynı pencere ve yöntemle, 1 TL nominal. Karşılaştırma için portföy VaR'ı 1 TL'ye ölçeklenerek aynı tabloda verilir |
| Portföy | 252 gözlemi tam olan hisseler. Günlük K/Z toplanır ve VaR bu seriden yeniden hesaplanır, böylece korelasyon tarihsel veride içeride kalır |

**Sınırlar:** %99,9 / 252 gözlemde sonuç tek bir güne dayanır ve oynaktır. Yahoo resmî bir kaynak değildir.
%10'un altında kalan düzeltilmemiş kurumsal işlemler tespit edilemez.

## Proje yapısı

```
main.py                     uçtan uca akış (liste → fiyat → VaR → Excel → e-posta / GCS)
src/tickers.py              KAP'tan pazar listesi, CSV yedeği
src/prices.py               Yahoo Finance (yfinance) fiyat çekme
src/var_calc.py             takvim, veri temizliği, hisse ve portföy VaR / ES
src/indices.py              XU030 / XU050 / XU100 endeks VaR'ı
src/report.py               Excel raporu (formüllü kontrol sütunu dahil)
src/mailer.py               SMTP ile e-posta
tests/test_var.py           internet gerektirmeyen birim testleri
tools/browser_fetch.js      sunucudan Yahoo'ya erişilemezse tarayıcıdan fiyat CSV'si indirme
deploy/gcp_setup.sh         Cloud Run Job + Cloud Scheduler + Secret Manager + GCS kurulumu
.github/workflows/ci.yml    her push'ta test; GCP'ye elle tetiklenen dağıtım
.github/workflows/daily-report.yml  her iş günü 19:10 raporu üretip e-postayla gönderir
```

## Çalıştırma

```bash
pip install -r requirements.txt
python -m tests.test_var                   # birim testleri
python main.py --no-mail                   # output/BIST_VaR_YYYYMMDD.xlsx
python main.py --no-mail --asof 2026-12-09 # belirli bir değerleme tarihi
python main.py --prices prices.csv         # tarayıcıdan indirilen fiyatlarla (tools/browser_fetch.js)
```

E-posta göndermek için `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` ve `MAIL_TO` ortam değişkenlerini tanımlayın.

## Otomatik günlük rapor (GitHub Actions)

`.github/workflows/daily-report.yml` her iş günü 19:10'da (İstanbul) GitHub'ın sunucularında çalışır. Adımları:
- Fiyatları çeker ve VaR'ı hesaplar.
- Excel'i e-postayla gönderir ve çalışmanın çıktılarına ekler.
- Resmî tatillerde rapor üretmez.

Bir kez yapılacak ayar: **Settings → Secrets and variables → Actions** altında `SMTP_USER` (gönderen Gmail), `SMTP_PASSWORD`
(Gmail uygulama şifresi) ve `MAIL_TO` (alıcı) tanımlanır. Alıcı adresi secret'ta durduğu için herkese açık repoda görünmez.
Elle çalıştırmak için: **Actions → daily-report → Run workflow** (isteğe bağlı değerleme tarihiyle).

## Alternatif: Google Cloud'da otomatik raporlama

```bash
gcloud auth login
PROJECT_ID=<proje> MAIL_TO=<alıcı> SMTP_USER=<gönderen> ./deploy/gcp_setup.sh
```

Bu betik şunları kurar:
- Container imajını derleyip **Cloud Run Job** oluşturur.
- **Cloud Scheduler** ile işi Pzt–Cum 19:10'da (İstanbul saati) tetikler.
- SMTP şifresini **Secret Manager**'da saklar.
- Raporları **Cloud Storage**'da arşivler.

Günde tek kısa çalışma, ücretsiz kotanın içinde kalır.

## Teknolojiler

Python · pandas · NumPy · openpyxl · yfinance · GitHub Actions · Docker · Google Cloud Run / Scheduler / Secret Manager / Storage
