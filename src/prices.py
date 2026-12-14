"""Yahoo Finance'ten günlük kapanış fiyatlarını çeker (THYAO -> THYAO.IS)."""
import logging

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
        data = yf.download(chunk, period=period, interval="1d", auto_adjust=adjusted,
                           progress=False, threads=True, group_by="column")
        close = data["Close"] if isinstance(data.columns, pd.MultiIndex) else data[["Close"]]
        if not isinstance(data.columns, pd.MultiIndex):
            close.columns = chunk
        frames.append(close)
        log.info("Fiyatlar: %d/%d", min(i + 100, len(symbols)), len(symbols))
    px = pd.concat(frames, axis=1)
    px.columns = [c.replace(".IS", "") for c in px.columns]
    px.index = pd.to_datetime(px.index).tz_localize(None).normalize()
    return px.sort_index()
