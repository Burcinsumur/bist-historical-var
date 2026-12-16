"""VaR sonuçlarını Excel'e yazar. Hisse sayfasında Excel formülüyle kontrol sütunu da vardır."""
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HDR = PatternFill("solid", fgColor="1F3864")
HFONT = Font(bold=True, color="FFFFFF")


def _sheet(wb, title, df, widths=None, fmt=None):
    ws = wb.create_sheet(title)
    ws.append(list(df.columns))
    for c in ws[1]:
        c.fill, c.font = HDR, HFONT
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for row in df.itertuples(index=False):
        ws.append(list(row))
    ws.freeze_panes = "B2"
    for i, col in enumerate(df.columns, 1):
        ws.column_dimensions[get_column_letter(i)].width = (widths or {}).get(col, 14)
        if fmt and col in fmt:
            for cell in ws.iter_cols(min_col=i, max_col=i, min_row=2):
                for c in cell:
                    c.number_format = fmt[col]
    return ws


def write_excel(path, summary, stock, pnl, rets, px, source, methodology_note, adjustments=None,
                idx_table=None, idx_rets=None):
    wb = Workbook()
    wb.remove(wb.active)

    ws = wb.create_sheet("Özet")
    ws.append(["Kalem", "Değer"])
    for c in ws[1]:
        c.fill, c.font = HDR, HFONT
    for k, v in summary.items():
        ws.append([k, v])
        if isinstance(v, float):
            ws.cell(ws.max_row, 2).number_format = "0.0000" if v < 1 else "#,##0.0000"
    ws.append([])
    ws.append(["Hisse listesi kaynağı", source])
    ws.append(["Fiyat kaynağı", "Yahoo Finance (.IS), düzeltilmiş kapanış"])
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 46, 40

    # Getiriler sayfası: A = tarih, sonraki sütunlar hisseler
    r = rets.copy()
    r.insert(0, "Tarih", r.index.date)
    col_of = {t: get_column_letter(i + 2) for i, t in enumerate(rets.columns)}
    last = len(r) + 1

    s = stock.copy()
    s["Kontrol: Excel PERCENTILE.INC"] = [
        f"=IFERROR(-PERCENTILE(Getiriler!{col_of[t]}2:{col_of[t]}{last},0.001)*E{i + 2},\"\")"
        if t in col_of else "" for i, t in enumerate(s["Hisse"])]
    money = "0.0000"
    _sheet(wb, "Hisse VaR", s, {"Hisse": 10, "Pazar": 9, "En kötü gün": 12},
           {"VaR %99.9 ampirik (TL)": money, "VaR %99.9 interpolasyon (TL)": money,
            "ES %99.9 (TL)": money, "Günlük vol": "0.00%", "Kontrol: Excel PERCENTILE.INC": money,
            "Son Fiyat": "#,##0.00"})

    if idx_table is not None:
        fmt = {c: "0.0000" for c in idx_table.columns if "TL)" in c and "Nominal" not in c}
        fmt.update({c: "0.00%" for c in idx_table.columns if c.startswith(("Günlük vol", "Portföyün en kötü"))})
        fmt.update({"Son kapanış": "#,##0.00", "Portföy K/Z ile korelasyon": "0.00"})
        _sheet(wb, "Endeksler", idx_table, {"Ad": 30, "En kötü gün": 12}, fmt)
        ir = idx_rets.copy()
        ir.insert(0, "Tarih", ir.index.date)
        _sheet(wb, "Endeks Getirileri", ir, {"Tarih": 12}, {c: "0.00%" for c in idx_rets.columns})
    _sheet(wb, "Portföy K-Z", pnl, {"Tarih": 12}, {c: "#,##0.0000" for c in pnl.columns[1:]})
    _sheet(wb, "Getiriler", r, {"Tarih": 12}, {c: "0.00%" for c in rets.columns})
    p = px.copy()
    p.insert(0, "Tarih", p.index.date)
    _sheet(wb, "Fiyatlar", p, {"Tarih": 12})
    if adjustments is not None and len(adjustments):
        _sheet(wb, "Veri Düzeltmeleri", adjustments, {"Tarih": 12}, {"Ham getiri": "0.00%"})

    ws = wb.create_sheet("Metodoloji")
    for line in methodology_note.strip().splitlines():
        ws.append([line])
    ws.column_dimensions["A"].width = 120
    wb.save(path)
