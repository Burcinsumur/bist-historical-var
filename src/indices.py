"""BIST 30 / 50 / 100 endekslerinin aynı yöntemle (1 gün, %99,9, 252 gün, 1 TL nominal) VaR'ı.

Endeksler portföyle aynı tarih penceresine hizalanır; böylece hisse portföyü ile
endeksler aynı günler üzerinden karşılaştırılır.
"""
import logging
import time

import numpy as np
import pandas as pd

from src.var_calc import hist_var

log = logging.getLogger(__name__)

INDICES = {"XU030": "BIST 30", "XU050": "BIST 50", "XU100": "BIST 100"}


def get_index_prices(codes=tuple(INDICES), period: str = "2y") -> pd.DataFrame:
    """Endeks kapanışları (Yahoo: XU100.IS). Bulunamayan endeks boş kalır, rapor yine üretilir."""
    import yfinance as yf

    out = {}
    for code in codes:
        for attempt in range(3):
            d = yf.download(f"{code}.IS", period=period, interval="1d", auto_adjust=True,
                            progress=False)
            if not d.empty:
                close = d["Close"]
                out[code] = close.iloc[:, 0] if isinstance(close, pd.DataFrame) else close
                break
            time.sleep(10 * (attempt + 1))
        else:
            log.warning("%s için Yahoo'dan veri alınamadı", code)
    if not out:
        return pd.DataFrame()
    px = pd.DataFrame(out)
    idx = pd.to_datetime(px.index)
    px.index = (idx.tz_localize(None) if idx.tz is not None else idx).normalize()
    return px.dropna(how="all").sort_index()


def index_var(idx_px: pd.DataFrame, window_dates: pd.DatetimeIndex, portfolio_pnl: pd.Series,
              conf: float = 0.999, nominal: float = 1.0):
    """window_dates: portföy hesabındaki 253 kapanış günü (ilk gün yalnızca baz fiyat).

    Döner: (endeks VaR tablosu, endeks günlük getirileri)
    """
    px = idx_px.reindex(idx_px.index.union(window_dates)).ffill(limit=5).reindex(window_dates)
    rets = px.pct_change(fill_method=None).iloc[1:]
    worst_day = portfolio_pnl.idxmin()
    rows = []
    for code, name in INDICES.items():
        r = rets[code].dropna() if code in rets else pd.Series(dtype=float)
        v = hist_var(r.to_numpy(dtype=float) * nominal, conf)
        both = pd.concat([r, portfolio_pnl], axis=1, join="inner").dropna()
        rows.append({
            "Endeks": code, "Ad": name, "Gözlem": v["n"],
            "Son kapanış": px[code].dropna().iloc[-1] if code in px and px[code].notna().any() else np.nan,
            "Nominal (TL)": nominal,
            "VaR %99.9 ampirik (TL)": v["var_emp"],
            "VaR %99.9 interpolasyon (TL)": v["var_interp"],
            "ES %99.9 (TL)": v["es"],
            "Günlük vol": r.std() if len(r) > 1 else np.nan,
            "En kötü gün": r.idxmin().date() if len(r) else None,
            f"Portföyün en kötü günündeki getiri ({worst_day:%d.%m.%Y})": r.get(worst_day, np.nan),
            "Portföy K/Z ile korelasyon": both.iloc[:, 0].corr(both.iloc[:, 1]) if len(both) > 2 else np.nan,
        })
    return pd.DataFrame(rows), rets
