"""Tarihsel simülasyon VaR (1 günlük, %99.9, 252 gözlem, her hisse 1 TL nominal).

Not: 252 gözlemde %0.1'lik kuyruk 0.252 gözleme denk gelir. Bu yüzden iki ölçü raporlanır:
  * VaR_ampirik     : ceil(252*0.001)=1. en kötü kayıp (konservatif, ana ölçü)
  * VaR_interpolasyon: Excel PERCENTILE.INC / numpy 'linear' ile en kötü 1. ve 2. kayıp arası
"""
import math

import numpy as np
import pandas as pd


PRICE_LIMIT = 0.105  # BIST Yıldız/Ana Pazar günlük fiyat marjı %10 (+ yuvarlama payı)


def returns_window(prices: pd.DataFrame, window: int = 252, max_ffill: int = 5, asof=None):
    """Son `window` iş günü için basit getiriler.

    Borsa günleri: en az yarısında fiyat bulunan tarihler. Böylece Yahoo'nun çoğu hissede
    boş bıraktığı günler (ör. kapanışı henüz yayımlanmamış gün) ve süren seans elenir.
    Tek tük eksik fiyatlar en fazla `max_ffill` gün ileri taşınır (o gün getiri = 0).
    """
    if asof is not None:
        prices = prices.loc[:pd.Timestamp(asof)]
    px = prices.loc[prices.notna().sum(axis=1) >= prices.shape[1] * 0.5]
    px = px.ffill(limit=max_ffill).tail(window + 1)
    rets = px.pct_change(fill_method=None).iloc[1:]
    return px, rets


def clean_corporate_actions(rets: pd.DataFrame, limit: float = PRICE_LIMIT):
    """Günlük fiyat marjını aşan getirileri 0'a çeker.

    Seans içinde ±%10'dan büyük hareket mümkün değildir; Yahoo'da görülen bu sıçramalar
    düzeltilmemiş bölünme / sermaye artırımıdır ve 99.9 VaR'ı tek başına belirler.
    Döner: (temiz getiriler, düzeltme listesi)
    """
    mask = rets.abs() > limit
    rows, cols = np.where(mask.to_numpy())
    log = [{"Hisse": rets.columns[c], "Tarih": rets.index[r].date(), "Ham getiri": rets.iat[r, c]}
           for r, c in zip(rows, cols)]
    return rets.mask(mask, 0.0), pd.DataFrame(log, columns=["Hisse", "Tarih", "Ham getiri"])


def hist_var(pnl: np.ndarray, conf: float = 0.999) -> dict:
    pnl = np.sort(pnl[~np.isnan(pnl)])
    n = len(pnl)
    if n == 0:
        return {"n": 0, "var_emp": np.nan, "var_interp": np.nan, "es": np.nan}
    k = max(1, math.ceil(n * (1 - conf)))
    return {
        "n": n,
        "var_emp": -pnl[k - 1],
        "var_interp": -np.quantile(pnl, 1 - conf, method="linear"),
        "es": -pnl[:k].mean(),
    }


def compute(prices: pd.DataFrame, tickers: pd.DataFrame, window: int = 252,
            conf: float = 0.999, nominal: float = 1.0, asof=None, clean: bool = True):
    px, rets = returns_window(prices, window, asof=asof)
    adjustments = pd.DataFrame(columns=["Hisse", "Tarih", "Ham getiri"])
    if clean:
        rets, adjustments = clean_corporate_actions(rets)
    pazar = tickers.set_index("ticker")["pazar"]

    rows = []
    for t in tickers["ticker"]:
        r = rets[t] if t in rets else pd.Series(dtype=float)
        v = hist_var(r.to_numpy(dtype=float) * nominal, conf)
        worst_day = r.idxmin().date() if r.notna().any() else None
        rows.append({
            "Hisse": t, "Pazar": pazar.get(t), "Gözlem": v["n"],
            "Son Fiyat": px[t].dropna().iloc[-1] if t in px and px[t].notna().any() else np.nan,
            "Nominal (TL)": nominal,
            "VaR %99.9 ampirik (TL)": v["var_emp"],
            "VaR %99.9 interpolasyon (TL)": v["var_interp"],
            "ES %99.9 (TL)": v["es"],
            "En kötü gün": worst_day,
            "Günlük vol": r.std(),
            "Portföyde": v["n"] == window,
        })
    stock = pd.DataFrame(rows).sort_values("VaR %99.9 ampirik (TL)", ascending=False)

    # Portföy: tam 252 gözlemi olan hisseler, her biri 1 TL
    members = stock.loc[stock["Portföyde"], "Hisse"].tolist()
    pnl = (rets[members] * nominal).sum(axis=1)
    pv = hist_var(pnl.to_numpy(), conf)
    undiv = stock.loc[stock["Portföyde"], "VaR %99.9 ampirik (TL)"].sum()

    pnl_by_market = pd.DataFrame({
        "Tarih": pnl.index.date,
        "Portföy K/Z (TL)": pnl.values,
        **{f"{m} K/Z (TL)": (rets[[t for t in members if pazar.get(t) == m]] * nominal).sum(axis=1).values
           for m in ["YILDIZ", "ANA"]},
    })

    summary = {
        "Hesap tarihi (son fiyat günü)": rets.index[-1].date(),
        "Pencere başlangıcı": rets.index[0].date(),
        "Gözlem sayısı": len(rets),
        "Güven seviyesi": conf,
        "Listedeki hisse": len(tickers),
        "Portföydeki hisse (tam 252 gözlem)": len(members),
        "Portföy nominali (TL)": len(members) * nominal,
        "Portföy VaR %99.9 ampirik (TL)": pv["var_emp"],
        "Portföy VaR %99.9 interpolasyon (TL)": pv["var_interp"],
        "Portföy ES %99.9 (TL)": pv["es"],
        "Portföy VaR / nominal": pv["var_emp"] / (len(members) * nominal),
        "Hisse VaR'ları toplamı (çeşitlendirmesiz)": undiv,
        "Çeşitlendirme etkisi (TL)": undiv - pv["var_emp"],
        "Portföy en kötü gün": pnl.idxmin().date(),
    }
    for m in ["YILDIZ", "ANA"]:
        summary[f"{m} alt-portföy VaR %99.9 ampirik (TL)"] = hist_var(
            pnl_by_market[f"{m} K/Z (TL)"].to_numpy(), conf)["var_emp"]
    summary["Veri düzeltmesi yapılan gün sayısı"] = len(adjustments)
    return summary, stock, pnl_by_market, rets, px, adjustments
