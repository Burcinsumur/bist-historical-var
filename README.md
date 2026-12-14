# BIST Yıldız + Ana Pazar — Tarihsel VaR Raporu

Borsa İstanbul Yıldız Pazar (149) ve Ana Pazar (396) paylarının her biri için ve hepsinden oluşan portföy için
**1 günlük, %99.9 güven seviyeli, 252 günlük tarihsel simülasyon VaR** hesaplar. Pozisyonlar 1'er TL nominal kabul edilir.
Çıktı Excel dosyasıdır ve e-posta ile gönderilir. Google Cloud üzerinde her iş günü otomatik çalışır.

## Ne yapar
1. **Hisse listesi:** KAP "Pazarlar" sayfasından güncel Yıldız ve Ana Pazar listesini çeker. Çekemezse `data/tickers.csv` dosyasını kullanır (Borsa İstanbul'un 01.10.2026 pazar dağılımı).
   > Not: SPK bülteni halka arz ve kota alma onaylarını duyurur. Hangi payın hangi pazarda olduğunu ise Borsa İstanbul belirler ve KAP'ta yayımlanır. Bu yüzden liste kaynağı olarak KAP kullanılır.
2. **Fiyatlar:** Yahoo Finance'ten (`KOD.IS`) bedelsiz ve temettüye göre düzeltilmiş günlük kapanışları çeker (`yfinance`).
3. **VaR:** Son 252 günlük getiriyi alır (`P(t)/P(t-1)-1`) ve 1 TL × getiri ile K/Z serisini oluşturur.
   * **Ampirik VaR:** 252×0,001 = 0,252, yukarı yuvarlanınca 1 eder. Yani bu ölçü **en kötü tek günün kaybıdır** ve ana ölçü olarak kullanılır.
   * **İnterpolasyonlu VaR:** Excel'deki `PERCENTILE(…;0,001)` ile aynıdır. Kontrol sütununda formülle yeniden hesaplanır.
   * **Portföy VaR:** Günlük portföy K/Z'si = tüm hisselerin K/Z toplamıdır. VaR bu seri üzerinden yeniden hesaplanır. Çeşitlendirme etkisi ayrıca raporlanır.
4. **Excel:** Dosyada şu sayfalar vardır: Özet, Hisse VaR, Portföy K-Z, Getiriler, Fiyatlar, Metodoloji.
5. **E-posta (SMTP)** gönderir ve Excel'i Cloud Storage'a arşivler.

## 1) Bilgisayarda deneme
```bash
pip install -r requirements.txt
python -m tests.test_var          # internet gerektirmeyen birim testleri
python main.py --no-mail          # output/BIST_VaR_YYYYMMDD.xlsx
# e-postayla:
export SMTP_USER=ben@firma.com SMTP_PASSWORD=... MAIL_TO=ben@firma.com,risk@firma.com
python main.py
```
Varsayılan SMTP sunucusu Office 365'tir (`smtp.office365.com:587`). Gmail için `SMTP_HOST=smtp.gmail.com` ayarlayın ve normal şifre yerine bir uygulama şifresi kullanın.

## 2) GitHub'a yükleme
```bash
cd bist-var
git init && git add . && git commit -m "BIST VaR raporu"
gh repo create bist-var --private --source . --push     # veya GitHub'da boş repo açıp:
# git remote add origin https://github.com/<kullanici>/bist-var.git && git push -u origin main
```

## 3) Google Cloud kurulumu (tek seferlik)
1. https://console.cloud.google.com adresinde bir hesap açın, yeni bir proje oluşturun ve **faturalandırmayı (billing)** bağlayın.
2. [gcloud CLI](https://cloud.google.com/sdk/docs/install) aracını kurun, ardından `gcloud auth login` komutunu çalıştırın.
3. Repo klasöründe şunu çalıştırın:
```bash
PROJECT_ID=projem MAIL_TO=ben@firma.com SMTP_USER=ben@firma.com ./deploy/gcp_setup.sh
```
Betik şunları kurar: API'ler, servis hesabı, Secret Manager (SMTP şifresini burada sorar), Artifact Registry imajı, **Cloud Run Job** ve **Cloud Scheduler**. Scheduler işi Pzt–Cum 19:10'da (İstanbul saati) çalıştırır.
Elle çalıştırmak için: `gcloud run jobs execute bist-var --region europe-west1`

Maliyet: günde tek çalışan kısa bir iş, Cloud Run ve Scheduler'ın ücretsiz kotası içinde kalır.

## 4) GitHub → GCP otomatik dağıtım (isteğe bağlı)
`.github/workflows/deploy.yml` dosyası `main` dalına her push yapıldığında testleri çalıştırır, imajı yeniden derler ve Cloud Run Job'u günceller.
Bunun için GitHub repo ayarlarında `GCP_PROJECT_ID`, `GCP_WIF_PROVIDER` ve `GCP_DEPLOY_SA` secret'larını tanımlayın
(Workload Identity Federation: https://github.com/google-github-actions/auth#setup).

## Parametreler
`--window 252` · `--conf 0.999` · `--no-kap` (yalnızca CSV listesi) · `--no-mail` · `--gcs-bucket <ad>`

## Bilinen sınırlar
* Yahoo Finance resmî bir veri kaynağı değildir. Bazı küçük hisselerde veri eksik ya da hatalı olabilir. Hisse VaR sayfasındaki "Gözlem" ve "En kötü gün" sütunlarını kontrol edin.
* 252 gözlemi tamamlanmamış hisseler (yeni halka arzlar, uzun süre işlemi durdurulanlar) tek başına raporlanır ama portföye dahil edilmez.
* KAP sayfasının yapısı değişirse liste otomatik olarak `data/tickers.csv` dosyasından alınır. Bu dosyayı pazar dönemlerinde (Ocak/Nisan/Temmuz/Ekim) güncelleyin.
