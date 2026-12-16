"""İnternetsiz birim testi: VaR mantığını sentetik veriyle doğrular."""
import numpy as np
import pandas as pd

from src.var_calc import compute, hist_var


def test_hist_var():
    pnl = np.arange(-10, 242, dtype=float)  # 252 gözlem, en kötü -10, ikinci -9
    v = hist_var(pnl, 0.999)
    assert v["var_emp"] == 10
    assert abs(v["var_interp"] - (10 - 0.251)) < 1e-12  # PERCENTILE.INC ile aynı


def test_portfolio():
    rng = np.random.default_rng(0)
    tk = pd.DataFrame({"ticker": ["AAA", "BBB", "CCC"], "pazar": ["YILDIZ", "ANA", "ANA"]})
    idx = pd.bdate_range("2025-01-01", periods=300)
    px = pd.DataFrame(100 * np.cumprod(1 + rng.normal(0, .02, (300, 3)), axis=0), idx, tk.ticker)
    px.iloc[:100, 2] = np.nan  # CCC yeni halka arz -> portföy dışı
    s, st, pnl, rets, _, adj = compute(px, tk)
    assert s["Gözlem sayısı"] == 252 and s["Portföydeki hisse (tam 252 gözlem)"] == 2
    expect = -(rets["AAA"] + rets["BBB"]).min()
    assert abs(s["Portföy VaR %99.9 ampirik (TL)"] - expect) < 1e-12
    assert s["Çeşitlendirme etkisi (TL)"] >= -1e-12


def test_corporate_action_cleaning():
    idx = pd.bdate_range("2025-01-01", periods=300)
    p = pd.Series(100.0, index=idx)
    p.iloc[200:] = 10.0  # 10:1 bölünme, Yahoo düzeltmemiş
    p.iloc[150] = 95.0   # normal -%5 gün
    tk = pd.DataFrame({"ticker": ["AAA"], "pazar": ["ANA"]})
    s, st, *_ , adj = compute(p.to_frame("AAA"), tk)
    assert len(adj) == 1 and abs(adj["Ham getiri"].iloc[0] + 0.9) < 1e-12
    assert abs(st["VaR %99.9 ampirik (TL)"].iloc[0] - 0.05) < 1e-12


def test_index_var():
    from src.indices import index_var
    dates = pd.bdate_range("2025-01-01", periods=253)
    idx = pd.DataFrame({"XU030": 100.0, "XU100": 100.0}, index=dates)
    idx.iloc[100:, 0] = 95.0                      # XU030: tek gün -%5
    pnl = pd.Series(0.0, index=dates[1:]); pnl.iloc[99] = -3.0
    t, r = index_var(idx, dates, pnl)
    x = t.set_index("Endeks")
    assert abs(x.loc["XU030", "VaR %99.9 ampirik (TL)"] - 0.05) < 1e-12
    assert x.loc["XU050", "Gözlem"] == 0           # veri yoksa boş satır, hata yok
    assert len(r) == 252


if __name__ == "__main__":
    test_hist_var()
    test_portfolio()
    test_corporate_action_cleaning()
    test_index_var()
    print("tüm testler geçti")
