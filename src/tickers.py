"""Yıldız Pazar + Ana Pazar hisse listesini getirir.

Öncelik: KAP 'Pazarlar' sayfaları (her çalıştırmada güncel liste).
Yedek : data/tickers.csv (1 Ekim 2026 Borsa İstanbul pazar dağılımı, 149 + 396 pay).
"""
import logging
import re
from pathlib import Path

import pandas as pd
import requests

log = logging.getLogger(__name__)

KAP_MARKETS = {
    "YILDIZ": "https://kap.org.tr/tr/Pazarlar?market=QklTVCBTVEFS",  # BIST STAR
    "ANA": "https://kap.org.tr/tr/Pazarlar?market=QklTVCBNQUlO",     # BIST MAIN
}
SEED = Path(__file__).resolve().parent.parent / "data" / "tickers.csv"
# KAP sayfasında hisse kodları 4-6 karakter büyük harf/rakam olarak geçer
CODE_RE = re.compile(r'"(?:stockCode|code)"\s*:\s*"([A-Z0-9]{4,6})"')


def _from_kap() -> pd.DataFrame:
    rows = []
    for pazar, url in KAP_MARKETS.items():
        html = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"}).text
        codes = sorted(set(CODE_RE.findall(html)))
        if len(codes) < 50:  # sayfa yapısı değiştiyse güvenme
            raise ValueError(f"KAP {pazar}: yalnızca {len(codes)} kod bulundu")
        rows += [(c, pazar) for c in codes]
    return pd.DataFrame(rows, columns=["ticker", "pazar"])


def get_tickers(use_kap: bool = True) -> tuple[pd.DataFrame, str]:
    if use_kap:
        try:
            df = _from_kap()
            log.info("KAP'tan %d hisse alındı", len(df))
            return df, "KAP Pazarlar sayfası"
        except Exception as e:  # noqa: BLE001
            log.warning("KAP listesi alınamadı (%s); yedek CSV kullanılıyor", e)
    df = pd.read_csv(SEED)
    return df, "data/tickers.csv (BIST 01.10.2026 pazar dağılımı)"
