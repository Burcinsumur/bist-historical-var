"""BIST Yıldız + Ana Pazar tarihsel VaR raporu (252 gün, %99.9, 1 TL nominal).

Kullanım:
  python main.py                 # hesapla, Excel üret, e-posta at (SMTP_* tanımlıysa)
  python main.py --no-mail       # yalnızca Excel üret
  python main.py --gcs-bucket X  # Excel'i ayrıca gs://X/var-raporlari/ altına arşivle
"""
import argparse
import logging
import os
from datetime import date

from src.prices import get_prices
from src.report import write_excel
from src.tickers import get_tickers
from src.var_calc import compute

METHOD = """
TARİHSEL SİMÜLASYON VaR — METODOLOJİ
Evren: Borsa İstanbul Yıldız Pazar + Ana Pazar payları (Alt Pazar, YİP, GİP hariç).
Veri: Yahoo Finance günlük kapanış, bedelsiz/temettü düzeltilmiş (auto_adjust). Sembol: KOD.IS
Pencere: son 252 işlem günü getirisi (253 kapanış). Getiri = P(t)/P(t-1) - 1.
Pozisyon: her hisse 1 TL nominal uzun pozisyon; 1 günlük K/Z = getiri x 1 TL.
Güven seviyesi: %99.9, elde tutma süresi 1 gün.
VaR ampirik: 252 x 0.001 = 0.252 -> yukarı yuvarlanır = 1. en kötü kayıp (konservatif, ana ölçü).
VaR interpolasyon: Excel PERCENTILE.INC(getiriler; 0.001) ile aynı; 1. ve 2. en kötü kayıp arasında doğrusal.
ES: kuyruktaki (1 gözlem) kayıpların ortalaması; 252 gözlemde ampirik VaR'a eşittir.
Portföy: 252 gözlemin tamamı olan hisseler, her biri 1 TL. Günlük portföy K/Z = hisse K/Z'lerinin toplamı;
  portföy VaR'ı bu seriden yeniden hesaplanır (korelasyon ve çeşitlendirme tarihsel veride zaten içeridedir).
Veri temizliği: ±%10,5'i aşan günlük getiriler (BIST fiyat marjı %10) düzeltilmemiş bölünme/
  sermaye artırımı sayılır ve 0 alınır; liste 'Veri Düzeltmeleri' sayfasındadır.
Endeksler: XU030, XU050, XU100 aynı pencere ve yöntemle, 1 TL nominal; karşılaştırma için portföy VaR'ı
  1 TL'ye ölçeklenerek aynı tabloda verilir. Endeks getirilerine veri temizliği uygulanmaz.
Eksik veri: borsa günü = hisselerin en az yarısında fiyat olan gün; tekil eksik fiyatlar en fazla 5 gün ileri taşınır.
  252 gözlemi eksik (yeni halka arz, uzun süre işlem durdurma) hisseler tek başına raporlanır, portföye alınmaz.
Uyarı: %99.9 ve 252 gözlemle sonuç tek bir günün kaybına dayanır; istikrarsızdır. Karşılaştırma için
  %99 ya da daha uzun pencere / filtrelenmiş HS kullanılabilir.
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", type=int, default=252)
    ap.add_argument("--conf", type=float, default=0.999)
    ap.add_argument("--no-mail", action="store_true")
    ap.add_argument("--no-kap", action="store_true", help="KAP yerine data/tickers.csv kullan")
    ap.add_argument("--gcs-bucket", default=os.getenv("GCS_BUCKET"))
    ap.add_argument("--out", default="output")
    ap.add_argument("--prices", default=None, help="Yahoo yerine CSV fiyat dosyası (tools/browser_fetch.js çıktısı)")
    ap.add_argument("--state-file", default=None,
                    help="Son gönderilen değerleme tarihinin tutulduğu dosya; aynı gün ikinci kez gönderilmez")
    ap.add_argument("--asof", default=None, help="Değerleme tarihi YYYY-MM-DD (vars. son tam gün)")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    tickers, source = get_tickers(use_kap=not a.no_kap)
    if a.prices:
        import pandas as pd
        prices = pd.read_csv(a.prices, index_col=0, parse_dates=True)
    else:
        prices = get_prices(tickers["ticker"].tolist())
    # Değerleme tarihi: kapanışı kesinleşmiş son seans. GitHub zamanlanmış görevleri saatlerce
    # gecikebildiği için, iş ne zaman çalışırsa çalışsın gün içi (seans devam eden) fiyat kullanılmaz.
    from datetime import datetime, timedelta, timezone
    now_ist = datetime.now(timezone.utc) + timedelta(hours=3)
    cutoff = now_ist.date() if now_ist.hour * 60 + now_ist.minute >= 18 * 60 + 30 \
        else now_ist.date() - timedelta(days=1)
    asof_limit = a.asof or cutoff.isoformat()
    covered = prices.loc[:asof_limit]
    covered = covered[covered.notna().sum(axis=1) >= prices.shape[1] * 0.5]
    session = covered.index.max().date()
    if a.state_file and not a.asof:
        last = open(a.state_file).read().strip() if os.path.exists(a.state_file) else ""
        if last and session.isoformat() <= last:
            logging.info("%s kapanışlı rapor zaten gönderildi (son: %s); çıkılıyor", session, last)
            return
    summary, stock, pnl, rets, px, adj = compute(prices, tickers, a.window, a.conf, asof=asof_limit)

    # Endeksler (XU030 / XU050 / XU100): aynı pencere, aynı yöntem, 1 TL nominal
    import pandas as pd
    from src.indices import get_index_prices, index_var
    port_pnl = pd.Series(pnl["Portföy K/Z (TL)"].to_numpy(), index=rets.index)
    try:
        idx_px = get_index_prices() if not a.prices else pd.DataFrame()
    except Exception as e:  # noqa: BLE001 - endeks verisi gelmezse ana rapor yine gitsin
        logging.warning("Endeks verisi alınamadı: %s", e)
        idx_px = pd.DataFrame()
    idx_table = idx_rets = None
    if not idx_px.empty:
        idx_table, idx_rets = index_var(idx_px, px.index, port_pnl, a.conf)
        n_port = summary["Portföydeki hisse (tam 252 gözlem)"]
        idx_table.loc[len(idx_table)] = {
            "Endeks": "PORTFÖY", "Ad": f"Eşit ağırlıklı {n_port} hisse (1 TL'ye ölçekli)",
            "Gözlem": len(port_pnl), "Nominal (TL)": 1.0,
            "VaR %99.9 ampirik (TL)": summary["Portföy VaR %99.9 ampirik (TL)"] / n_port,
            "VaR %99.9 interpolasyon (TL)": summary["Portföy VaR %99.9 interpolasyon (TL)"] / n_port,
            "ES %99.9 (TL)": summary["Portföy ES %99.9 (TL)"] / n_port,
            "Günlük vol": port_pnl.std() / n_port,
            "En kötü gün": port_pnl.idxmin().date()}
        for _, r in idx_table.iloc[:-1].iterrows():
            summary[f"{r['Endeks']} VaR %99.9 (1 TL)"] = r["VaR %99.9 ampirik (TL)"]

    os.makedirs(a.out, exist_ok=True)
    asof = summary["Hesap tarihi (son fiyat günü)"]
    path = os.path.join(a.out, f"BIST_VaR_{asof:%Y%m%d}.xlsx")
    write_excel(path, summary, stock, pnl, rets, px, source, METHOD, adj, idx_table, idx_rets)
    logging.info("Excel yazıldı: %s", path)

    if a.gcs_bucket:
        from google.cloud import storage
        storage.Client().bucket(a.gcs_bucket).blob(f"var-raporlari/{os.path.basename(path)}") \
            .upload_from_filename(path)

    if not a.no_mail and os.getenv("SMTP_USER"):
        from src.mailer import send_report
        n = summary["Portföydeki hisse (tam 252 gözlem)"]
        pvar = summary["Portföy VaR %99.9 ampirik (TL)"]
        undiv = summary["Hisse VaR'ları toplamı (çeşitlendirmesiz)"]
        body = (f"BIST Yıldız + Ana Pazar tarihsel VaR raporu ({asof:%d.%m.%Y}).\n\n"
                f"Portföy: {n} hisse x 1 TL\n"
                f"Portföy VaR %99.9 (1 gün): {pvar:.4f} TL\n"
                f"Çeşitlendirmesiz toplam: {undiv:.4f} TL\n")
        if idx_table is not None:
            body += "\nEndeksler (1 TL nominal, VaR %99.9, 1 gün):\n" + "".join(
                f"  {r['Endeks']}: {r['VaR %99.9 ampirik (TL)']:.4f} TL\n" for _, r in idx_table.iterrows())
        send_report(path, f"BIST VaR Raporu - {asof:%d.%m.%Y}", body)
        logging.info("E-posta gönderildi")
        if a.state_file and not a.asof:
            os.makedirs(os.path.dirname(a.state_file) or ".", exist_ok=True)
            with open(a.state_file, "w") as f:
                f.write(asof.isoformat() + "\n")


if __name__ == "__main__":
    main()
