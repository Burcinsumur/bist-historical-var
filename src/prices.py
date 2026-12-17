"""Yahoo Finance'ten günlük kapanış fiyatlarını çeker (THYAO -> THYAO.IS)."""
import logging
import time

import pandas as pd
import yfinance as yf

log = logging.getLogger(__name__)


def get_prices(tickers: list[str], period: str = "2y", adjusted: bool = True) -> pd.DataFrame:
    """Satırlar tarih, sütunlar hisse kodu olan kapanış fiyatı tablosu döner.

    adjusted=True: bedelsiz/temettü düzeltilmiş kapanış. BIST'te bedelsiz sermaye
    artırımları çok sık; düzeltilmemiş fiyat bölünme gününde sahte -%50 gibi
    getiriler üretip 99.9 VaR'ı bozar.
    """
    symbols = [f"{t}.IS" for t in tickers]
    frames = []
    for i in range(0, len(symbols), 100):  # 100'lük gruplar: Yahoo limitlerine takılmamak için
        chunk = symbols[i:i + 100]
        for attempt in range(4):  # Yahoo bulut IP'lerini zaman zaman sınırlar
            data = yf.download(chunk, period=period, interval="1d", auto_adjust=adjusted,
                               progress=False, threads=True, group_by="column")
            if not data.empty and data["Close"].notna().any().sum() > len(chunk) * 0.8:
                break
            log.warning("Fiyat grubu eksik geldi, %d. deneme", attempt + 1)
            time.sleep(20 * (attempt + 1))
        else:
            raise RuntimeError(f"Yahoo'dan fiyat alınamadı: {chunk[:3]}...")
        close = data["Close"] if isinstance(data.columns, pd.MultiIndex) else data[["Close"]]
        if not isinstance(data.columns, pd.MultiIndex):
            close.columns = chunk
        frames.append(close)
        log.info("Fiyatlar: %d/%d", min(i + 100, len(symbols)), len(symbols))
    px = pd.concat(frames, axis=1)
    # Paralel indirmede tek tük hisseler düşebiliyor (yfinance önbellek kilidi); tek tek yeniden dene
    missing = [c for c in px.columns if px[c].isna().all()]
    for sym in missing:
        d = yf.download(sym, period=period, interval="1d", auto_adjust=adjusted,
                        progress=False, threads=False)
        if not d.empty:
            close = d["Close"]
            px[sym] = close.iloc[:, 0] if isinstance(close, pd.DataFrame) else close
    if missing:
        log.info("Tek tek yeniden denenen: %d hisse", len(missing))
    px.columns = [c.replace(".IS", "") for c in px.columns]
    idx = pd.to_datetime(px.index)
    px.index = (idx.tz_localize(None) if idx.tz is not None else idx).normalize()
    px = px.dropna(how="all")
    return px.sort_index()
